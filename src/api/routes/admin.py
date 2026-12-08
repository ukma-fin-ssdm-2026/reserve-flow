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
from errors import AppError, ErrorCode, ErrorDetail, error_responses
from models import (
    AuditAction,
    AuditLog,
    EntityType,
    ModerationStatus,
    Room,
    User,
    UserNotification,
)
from models import Role as UserRole
from schemas.audit import AuditLogOut
from schemas.auth import AdminUserOut, Role, UserBlockUpdate, UserRoleUpdate
from schemas.common import Page, PaginationParams, page_of, pagination_params
from schemas.rooms import ModerationStatusEnum, RoomModerationIn, RoomOut, RoomProviderUpdate
from services.exceptions import (
    CannotBlockAdmin,
    CannotChangeAdminRole,
    InvalidRoomModerationTransition,
    InvalidRoomProvider,
    ProviderHasRooms,
    RoomNotFound,
    UserNotFound,
)
from services.email import notify_user_by_email
from services.rooms import (
    load_rooms_context,
    moderate_room,
    reassign_room_provider,
    room_to_out,
)
from services.users import set_user_blocked, set_user_role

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
    emails, reasons, blocked = load_rooms_context(session, rows)
    return page_of([room_to_out(r, emails, reasons, blocked) for r in rows], params, total)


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

    emails, reasons, blocked = load_rooms_context(session, [room])
    return room_to_out(room, emails, reasons, blocked)


@router.patch(
    "/rooms/{room_id}/provider",
    response_model=RoomOut,
    summary="Призначити приміщенню іншого постачальника",
    description=(
        "Змінює відповідального постачальника приміщення (FR-012). Так адміністратор "
        "розморожує приміщення заблокованого постачальника: після призначення воно знову "
        "з'являється в пошуку й приймає бронювання (якщо погоджене). Наявні бронювання й "
        "слоти переходять разом із приміщенням.\n\n"
        "Новим постачальником може бути лише незаблокований користувач із роллю `Provider`, "
        "інакше `422`. Призначення поточного постачальника нічого не змінює. Зміна "
        "записується в журнал аудиту (`RoomProviderChanged`)."
    ),
    responses=error_responses(401, 403, 404, 422, 503),
)
def reassign_room_provider_request(
    room_id: Annotated[UUID, Path(description="ID приміщення")],
    payload: RoomProviderUpdate,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> RoomOut:
    try:
        room = reassign_room_provider(
            session,
            room_id=room_id,
            provider_id=payload.provider_id,
            admin_id=UUID(str(current_user.id)),
        )
    except RoomNotFound:
        raise AppError(
            status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Кімнату не знайдено"
        ) from None
    except InvalidRoomProvider:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            ErrorCode.VALIDATION_ERROR,
            "Новим відповідальним може бути лише незаблокований постачальник",
            details=[
                ErrorDetail(
                    field="provider_id",
                    issue="Користувача не знайдено, він не постачальник або заблокований",
                )
            ],
        ) from None

    emails, reasons, blocked = load_rooms_context(session, [room])
    return room_to_out(room, emails, reasons, blocked)


def _user_to_admin_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=Role(user.role.value),
        is_blocked=user.is_blocked,
    )


@router.get(
    "/users",
    response_model=Page[AdminUserOut],
    summary="Список користувачів для адміністрування",
    description=(
        "Повертає сторінку облікових записів користувачів із фільтрами за роллю та статусом "
        "блокування (US-008, FR-012). Доступно лише для ролі `Admin`."
    ),
    responses=error_responses(401, 403, 422, 503),
)
def list_admin_users(
    session: Annotated[Session, Depends(get_session)],
    params: Annotated[PaginationParams, Depends(pagination_params)],
    role: Annotated[Role | None, Query(description="Фільтр за роллю користувача")] = None,
    is_blocked: Annotated[bool | None, Query(description="Фільтр за статусом блокування")] = None,
) -> Page[AdminUserOut]:
    stmt = select(User)
    if role is not None:
        stmt = stmt.where(User.role == role.value)
    if is_blocked is not None:
        stmt = stmt.where(User.is_blocked == is_blocked)

    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = session.exec(
        stmt.order_by(User.is_blocked.desc(), User.email, User.id)
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return page_of([_user_to_admin_out(u) for u in rows], params, total)


@router.patch(
    "/users/{user_id}",
    response_model=AdminUserOut,
    summary="Заблокувати або розблокувати користувача",
    description=(
        "Змінює прапорець `is_blocked` облікового запису користувача (US-008, FR-012, D-03). "
        "Заблокований користувач миттєво втрачає доступ за наявним токеном (`401`) і не може "
        "увійти знову (`403`).\n\n"
        "Спроба заблокувати власний акаунт або іншого адміністратора → `403 FORBIDDEN`.\n\n"
        "Блокування постачальника заморожує його приміщення: вони зникають із пошуку й не "
        "приймають нових бронювань, доки адміністратор не призначить іншого постачальника "
        "(`PATCH /admin/rooms/{room_id}/provider`) або не розблокує цього. Бронювання `Pending` "
        "у цих приміщеннях автоматично відхиляються, клієнти отримують сповіщення; "
        "`Confirmed` залишаються чинними (FR-012)."
    ),
    responses=error_responses(401, 403, 404, 422, 503),
)
def update_admin_user_block(
    user_id: Annotated[UUID, Path(description="ID користувача")],
    payload: UserBlockUpdate,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> AdminUserOut:
    try:
        user, rejected = set_user_blocked(
            session,
            user_id,
            is_blocked=payload.is_blocked,
            admin_id=UUID(str(current_user.id)),
            reason=payload.reason,
        )
    except UserNotFound:
        raise AppError(
            status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Користувача не знайдено"
        ) from None
    except CannotBlockAdmin:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            ErrorCode.FORBIDDEN,
            "Неможливо заблокувати акаунт адміністратора",
        ) from None

    if payload.is_blocked:
        reason_ua = f" Причина: {payload.reason}" if payload.reason else ""
        reason_en = f" Reason: {payload.reason}" if payload.reason else ""
        subject = "Reserve Flow: обліковий запис заблоковано / Account blocked"
        body = (
            f"Ваш обліковий запис у системі Reserve Flow заблоковано адміністратором.{reason_ua}"
            "\n\n"
            f"Your Reserve Flow account has been blocked by an administrator.{reason_en}"
        )
    else:
        subject = "Reserve Flow: обліковий запис розблоковано / Account unblocked"
        body = (
            "Ваш обліковий запис у системі Reserve Flow розблоковано адміністратором."
            "\n\n"
            "Your Reserve Flow account has been unblocked by an administrator."
        )

    notify_user_by_email(
        session,
        to_email=user.email,
        subject=subject,
        body=body,
        entity_id=user.id,
    )
    _email_rejected_clients(session, rejected)
    return _user_to_admin_out(user)


def _email_rejected_clients(session: Session, notifications: list[UserNotification]) -> None:
    """Надсилає клієнтам email про бронювання, відхилені через блокування постачальника."""
    if not notifications:
        return
    user_ids = {n.user_id for n in notifications}
    emails = dict(session.exec(select(User.id, User.email).where(User.id.in_(user_ids))).all())
    for notification in notifications:
        to_email = emails.get(notification.user_id)
        if to_email is None:
            continue
        notify_user_by_email(
            session,
            to_email=to_email,
            subject="Reserve Flow: бронювання відхилено",
            body=f"{notification.message_ua}\n\n{notification.message_en}",
            entity_id=notification.id,
        )


@router.patch(
    "/users/{user_id}/role",
    response_model=AdminUserOut,
    summary="Змінити роль користувача",
    description=(
        "Призначає користувачу роль `Client`, `Provider` або `Admin` (FR-001, FR-012). "
        "Самостійно обрати роль не можна: кожен новий користувач — клієнт, а постачальника "
        "чи адміністратора призначає адміністратор. Зміна фіксується в журналі дій "
        "(`UserRoleChanged`), а наявні токени користувача одразу стають недійсними (`401`), "
        "тож він входить знову вже з новою роллю.\n\n"
        "Та сама роль — без змін і без запису в журнал. Спроба змінити власну роль "
        "або роль іншого адміністратора → `403 FORBIDDEN`.\n\n"
        "Постачальнику, який ще відповідає за приміщення, роль не змінюється → "
        "`409 PROVIDER_HAS_ROOMS`: спершу призначте приміщення іншому постачальнику "
        "(`PATCH /admin/rooms/{room_id}/provider`, FR-012)."
    ),
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
def update_admin_user_role(
    user_id: Annotated[UUID, Path(description="ID користувача")],
    payload: UserRoleUpdate,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> AdminUserOut:
    try:
        user = set_user_role(
            session,
            user_id,
            role=UserRole(payload.role.value),
            admin_id=UUID(str(current_user.id)),
        )
    except UserNotFound:
        raise AppError(
            status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Користувача не знайдено"
        ) from None
    except CannotChangeAdminRole:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            ErrorCode.FORBIDDEN,
            "Неможливо змінити власну роль або роль адміністратора",
        ) from None
    except ProviderHasRooms as exc:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.PROVIDER_HAS_ROOMS,
            f"Постачальник відповідає за приміщення ({exc.rooms_count}): спершу призначте їх "
            "іншому постачальнику на вкладці «Модерація приміщень»",
        ) from None
    return _user_to_admin_out(user)


# Використання ШІ: роутер підготовлено за допомогою ШІ Gemini;
# перевірено та затверджено учасником команди.
