"""Адміністративні кінцеві точки: модерація приміщень (FR-011) і журнал аудиту (FR-013)."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy import case
from sqlmodel import Session, func, select

from config import API_PREFIX
from db import get_session
from deps import CurrentUser, require_role
from errors import AppError, ErrorCode, error_responses
from models import AuditAction, AuditLog, EntityType, ModerationStatus, Room, User
from schemas.audit import AuditLogOut
from schemas.auth import Role
from schemas.common import Page, PaginationParams, page_of, pagination_params
from schemas.rooms import ModerationStatusEnum, RoomModerationIn, RoomOut
from services.exceptions import InvalidRoomModerationTransition, RoomNotFound
from services.rooms import load_rooms_context, moderate_room, room_to_out

# Доступ виключно для адміністратора (FR-002, SEC-001): без токена -> 401, інша роль -> 403.
router = APIRouter(
    prefix=f"{API_PREFIX}/admin",
    tags=["admin"],
    dependencies=[Depends(require_role(Role.ADMIN))],
)


def _as_utc(value: datetime) -> datetime:
    """Нормалізує naive-час із SQLite до timezone-aware UTC."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _load_user_emails(session: Session, rows: list[AuditLog]) -> dict[UUID, str]:
    """Підвантажує email користувачів сторінки одним запитом IN (...) без N+1."""
    user_ids = {row.user_id for row in rows if row.user_id is not None}
    if not user_ids:
        return {}
    pairs = session.exec(select(User.id, User.email).where(User.id.in_(user_ids))).all()
    return dict(pairs)


def _to_out(entry: AuditLog, emails: dict[UUID, str]) -> AuditLogOut:
    return AuditLogOut(
        id=entry.id,
        actor_type=entry.actor_type,
        user_id=entry.user_id,
        user_email=emails.get(entry.user_id) if entry.user_id is not None else None,
        action=entry.action,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        details=entry.details,
        timestamp=_as_utc(entry.timestamp),
    )


@router.get(
    "/audit-logs",
    response_model=Page[AuditLogOut],
    summary="Переглянути системний журнал аудиту",
    description=(
        "Повертає сторінку записів системного журналу аудиту за спаданням часу "
        "(найновіші події першими, FR-013, US-002). Доступно лише для ролі `Admin`.\n\n"
        "Усі фільтри необов'язкові й виконуються на рівні SQL:\n"
        "* `action` — тип дії (`BookingCreated`, `BookingConfirmed`, `BookingRejected`, "
        "`BookingCancelled`, `SlotStatusChanged` тощо);\n"
        "* `user_id` — ID користувача, який виконав дію;\n"
        "* `entity_type` — тип об'єкта (`Booking`, `TimeSlot`, `Room`, `User`, `Notification`);\n"
        "* `entity_id` — ID конкретного об'єкта."
    ),
    responses=error_responses(401, 403, 422, 503),
)
def list_audit_logs(
    session: Annotated[Session, Depends(get_session)],
    params: Annotated[PaginationParams, Depends(pagination_params)],
    action: Annotated[AuditAction | None, Query(description="Фільтр за типом дії")] = None,
    user_id: Annotated[
        UUID | None, Query(description="Фільтр за ID користувача-ініціатора")
    ] = None,
    entity_type: Annotated[EntityType | None, Query(description="Фільтр за типом сутності")] = None,
    entity_id: Annotated[UUID | None, Query(description="Фільтр за ID сутності")] = None,
) -> Page[AuditLogOut]:
    stmt = select(AuditLog)
    if action is not None:
        stmt = stmt.where(AuditLog.action == action)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)

    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = session.exec(
        stmt.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    emails = _load_user_emails(session, list(rows))
    return page_of([_to_out(entry, emails) for entry in rows], params, total)


@router.get(
    "/rooms",
    response_model=Page[RoomOut],
    summary="Список приміщень для модерації",
    description=(
        "Повертає приміщення усіх постачальників для адміністрування й модерації "
        "(FR-011, US-001). За замовчуванням запити у статусі `Pending` ідуть першими."
    ),
    responses=error_responses(401, 403, 422, 503),
)
def list_admin_rooms(
    session: Annotated[Session, Depends(get_session)],
    params: Annotated[PaginationParams, Depends(pagination_params)],
    status_filter: Annotated[
        ModerationStatusEnum | None,
        Query(alias="status", description="Фільтр за статусом модерації"),
    ] = None,
) -> Page[RoomOut]:
    stmt = select(Room)
    if status_filter is not None:
        stmt = stmt.where(Room.moderation_status == ModerationStatus(status_filter.value))

    pending_first = case((Room.moderation_status == ModerationStatus.PENDING, 0), else_=1)
    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = list(
        session.exec(
            stmt.order_by(pending_first, Room.building_ua, Room.room_number, Room.id)
            .offset(params.offset)
            .limit(params.limit)
        ).all()
    )
    emails, reasons = load_rooms_context(session, rows)
    return page_of([room_to_out(r, emails, reasons) for r in rows], params, total)


@router.patch(
    "/rooms/{room_id}",
    response_model=RoomOut,
    summary="Погодити або відхилити запит на приміщення",
    description=(
        "Змінює статус модерації приміщення з `Pending` на `Approved` або `Rejected` "
        "(FR-011, US-001, D-03).\n\n"
        "* `Approved` — фіксує `approved_by`, створює вільні слоти у розкладі (якщо їх ще "
        "немає) і публікує приміщення в пошуку;\n"
        "* `Rejected` — вимагає непорожню причину `reason` (від 3 символів, інакше `422`), "
        "приміщення не з'являється в пошуку."
    ),
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
def moderate_room_request(
    room_id: Annotated[UUID, Path(description="ID приміщення")],
    payload: RoomModerationIn,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> RoomOut:
    try:
        room = moderate_room(
            session=session,
            room_id=room_id,
            admin_id=UUID(str(current_user.id)),
            decision=ModerationStatus(payload.moderation_status.value),
            reason=payload.reason,
        )
    except RoomNotFound:
        raise AppError(
            status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Кімнату не знайдено"
        ) from None
    except InvalidRoomModerationTransition:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.INVALID_STATUS_TRANSITION,
            "Модерувати можна лише приміщення зі статусом Pending",
        ) from None

    emails, reasons = load_rooms_context(session, [room])
    return room_to_out(room, emails, reasons)


# Використання ШІ: роутер підготовлено за допомогою ШІ Gemini;
# перевірено та затверджено учасником команди.
