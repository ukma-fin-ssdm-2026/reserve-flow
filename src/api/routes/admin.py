"""Адміністративні кінцеві точки: перегляд і фільтрація журналу аудиту (FR-013, US-002)."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, func, select

from config import API_PREFIX
from db import get_session
from deps import require_role
from errors import error_responses
from models import AuditAction, AuditLog, EntityType, User
from schemas.audit import AuditLogOut
from schemas.auth import Role
from schemas.common import Page, PaginationParams, page_of, pagination_params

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


# Використання ШІ: роутер підготовлено за допомогою ШІ Gemini;
# перевірено та затверджено учасником команди.
