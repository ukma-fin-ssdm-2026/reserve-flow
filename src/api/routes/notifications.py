"""Кінцеві точки внутрішніх сповіщень користувача (US-004, TC-010)."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlmodel import Session, func, select

from config import API_PREFIX
from db import get_session
from deps import CurrentUser, get_current_user
from errors import AppError, ErrorCode, error_responses
from models import UserNotification
from schemas.common import Page, PaginationParams, page_of, pagination_params
from schemas.notifications import NotificationReadUpdate, UserNotificationOut

# Усі кінцеві точки потребують токена (D-06): кожен бачить лише власні сповіщення.
router = APIRouter(
    prefix=f"{API_PREFIX}/notifications",
    tags=["notifications"],
    dependencies=[Depends(get_current_user)],
)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _to_out(item: UserNotification) -> UserNotificationOut:
    return UserNotificationOut(
        id=item.id,
        booking_id=item.booking_id,
        event_type=item.event_type,
        message_ua=item.message_ua,
        message_en=item.message_en,
        is_read=item.is_read,
        created_at=_as_utc(item.created_at),
    )


@router.get(
    "",
    response_model=Page[UserNotificationOut],
    summary="Отримати власні сповіщення",
    description=(
        "Повертає сторінку внутрішніх сповіщень поточного користувача за спаданням часу "
        "(US-004, TC-010). Параметр `unread_only=true` повертає лише непрочитані."
    ),
    responses=error_responses(401, 422, 503),
)
def list_notifications(
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    params: Annotated[PaginationParams, Depends(pagination_params)],
    unread_only: Annotated[
        bool, Query(description="Повернути лише непрочитані сповіщення")
    ] = False,
) -> Page[UserNotificationOut]:
    stmt = select(UserNotification).where(UserNotification.user_id == UUID(str(current_user.id)))
    if unread_only:
        stmt = stmt.where(UserNotification.is_read.is_(False))

    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = session.exec(
        stmt.order_by(UserNotification.created_at.desc(), UserNotification.id.desc())
        .offset(params.offset)
        .limit(params.limit)
    ).all()
    return page_of([_to_out(item) for item in rows], params, total)


@router.patch(
    "/{notification_id}",
    response_model=UserNotificationOut,
    summary="Позначити сповіщення прочитаним",
    description="Змінює статус прочитання (`is_read`) власного сповіщення (D-03).",
    responses=error_responses(401, 403, 404, 422, 503),
)
def mark_notification_read(
    notification_id: Annotated[UUID, Path(description="ID сповіщення")],
    payload: NotificationReadUpdate,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> UserNotificationOut:
    item = session.get(UserNotification, notification_id)
    if item is None:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Сповіщення не знайдено")
    if str(item.user_id) != str(current_user.id):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            ErrorCode.FORBIDDEN,
            "Немає доступу до чужого сповіщення",
        )
    item.is_read = payload.is_read
    session.add(item)
    session.commit()
    session.refresh(item)
    return _to_out(item)


# Використання ШІ: роутер підготовлено за допомогою ШІ Gemini; перевірено учасником команди.
