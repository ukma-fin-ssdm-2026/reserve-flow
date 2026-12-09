"""Кінцеві точки для роботи з бронюваннями.

POST, GET і PATCH працюють із базою даних.
Створення бронювання використовує services/bookings.py.
"""

import logging
from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlmodel import Session, delete, func, select, update

from config import API_PREFIX
from db import get_session
from deps import get_current_user, require_role
from errors import AppError, ErrorCode, error_responses
from models import (
    ActorType,
    AuditAction,
    AuditLog,
    Booking,
    EntityType,
    Notification,
    NotificationStatus,
    Room,
    TimeSlot,
    User,
    UserNotification,
)
from models import BookingStatus as DbBookingStatus
from schemas.auth import Role, UserOut
from schemas.bookings import (
    BookingCreate,
    BookingOut,
    BookingSlotInfo,
    BookingStatus,
    BookingUpdate,
)
from schemas.common import Page, PaginationParams, page_of, pagination_params
from services import bookings as booking_engine
from services.cancellation import can_cancel
from services.email import notify_user_by_email
from services.exceptions import SlotNotFound, SlotUnavailable
from services.notifications import build_booking_decision_notification
from services.rooms import lock_slot

logger = logging.getLogger("reserve_flow.api")

# Усі кінцеві точки bookings потребують токена (D-06): без нього -> 401.
router = APIRouter(
    prefix=f"{API_PREFIX}/bookings",
    tags=["bookings"],
    dependencies=[Depends(get_current_user)],
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _slot_info(slot: TimeSlot | None, room: Room | None) -> BookingSlotInfo | None:
    if slot is None or room is None:
        return None
    return BookingSlotInfo(
        start_time=_as_utc(slot.start_time),
        end_time=_as_utc(slot.end_time),
        room_id=room.id,
        room_name=room.name_ua,
        building=room.building_ua.value,
        room_number=room.room_number,
    )


def _as_utc(value: datetime) -> datetime:
    # SQLite повертає naive-час; у БД він зберігається в UTC
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _load_slot_info(session: Session, bookings: list[Booking]) -> dict[UUID, BookingSlotInfo]:
    """Слоти й приміщення для сторінки бронювань — два запити `IN (...)` замість N+1."""
    slot_ids = {b.slot_id for b in bookings}
    if not slot_ids:
        return {}
    slots = session.exec(select(TimeSlot).where(TimeSlot.id.in_(slot_ids))).all()
    room_ids = {s.room_id for s in slots}
    rooms = {r.id: r for r in session.exec(select(Room).where(Room.id.in_(room_ids))).all()}
    info = {}
    for slot in slots:
        slot_info = _slot_info(slot, rooms.get(slot.room_id))
        if slot_info is not None:
            info[slot.id] = slot_info
    return info


def _to_out(booking: Booking, slot_info: BookingSlotInfo | None = None) -> BookingOut:
    return BookingOut(
        id=booking.id,
        slot_id=booking.slot_id,
        user_id=booking.client_id,
        status=booking.status.value,
        purpose=booking.purpose,
        reason=booking.rejection_reason,
        created_at=booking.created_at,
        slot=slot_info,
    )


def _can_view(session: Session, user: UserOut, booking: Booking) -> bool:
    """Клієнт бачить свої бронювання, постачальник — на свої кімнати, адмін — усі."""
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.CLIENT:
        return str(booking.client_id) == str(user.id)

    # Перевірка для постачальника: чи належить кімната слота цього постачальника
    slot = session.get(TimeSlot, booking.slot_id)
    if not slot:
        return False
    room = session.get(Room, slot.room_id)
    if not room:
        return False
    return str(room.provider_id) == str(user.id)


def _visible_bookings(user: UserOut):
    """Запит бронювань, які бачить користувач, — та сама логіка, що й `_can_view`, але в SQL."""
    stmt = select(Booking)
    if user.role == Role.ADMIN:
        return stmt
    user_id = UUID(str(user.id))
    if user.role == Role.CLIENT:
        return stmt.where(Booking.client_id == user_id)
    return (
        stmt.join(TimeSlot, TimeSlot.id == Booking.slot_id)
        .join(Room, Room.id == TimeSlot.room_id)
        .where(Room.provider_id == user_id)
    )


def _get_booking_or_404(session: Session, booking_id: UUID) -> Booking:
    booking = session.get(Booking, booking_id)
    if booking is None:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Бронювання не знайдено")
    return booking


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=BookingOut,
    summary="Створити нове бронювання",
    description=(
        "Бронює вільний слот (FR-005). Нове бронювання має статус `Pending`. "
        "У разі успіху повертає `201` та заголовок `Location`.\n\n"
        "* `404` — слота не існує;\n"
        "* `409 SLOT_UNAVAILABLE` — слот закрито постачальником "
        "або він уже має активне бронювання;\n"
        "* `503 SERVICE_UNAVAILABLE` — БД не відповіла вчасно (зокрема слот заблоковано "
        "паралельним бронюванням довше за тайм-аут); повторіть після `Retry-After`."
    ),
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
def create_booking(
    booking_in: BookingCreate,
    response: Response,
    current_user: Annotated[UserOut, Depends(require_role(Role.CLIENT))],
    session: Annotated[Session, Depends(get_session)],
) -> BookingOut:
    try:
        # Бронювання й AuditLog (FR-013) зберігаються в одній транзакції сервісу
        booking = booking_engine.create_booking(
            session,
            client_id=UUID(str(current_user.id)),
            slot_id=booking_in.slot_id,
            purpose=booking_in.purpose,
            now=_now(),
        )
    except SlotNotFound:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Слот не знайдено") from None
    except SlotUnavailable:
        raise AppError(
            status.HTTP_409_CONFLICT, ErrorCode.SLOT_UNAVAILABLE, "Обраний час уже зайнято"
        ) from None

    response.headers["Location"] = f"{API_PREFIX}/bookings/{booking.id}"
    return _to_out(booking, _load_slot_info(session, [booking]).get(booking.slot_id))


@router.get(
    "",
    response_model=Page[BookingOut],
    summary="Отримати список бронювань",
    description=(
        "Повертає сторінку бронювань з фільтром за статусом із БД. Клієнт бачить свої бронювання, "
        "постачальник — бронювання на свої кімнати, адміністратор — усі."
    ),
    responses=error_responses(401, 422),
)
def get_bookings(
    current_user: Annotated[UserOut, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
    params: Annotated[PaginationParams, Depends(pagination_params)],
    status_filter: Annotated[
        BookingStatus | None,
        Query(alias="status", description="Фільтр за статусом"),
    ] = None,
) -> Page[BookingOut]:
    # Лаб 9, №5 (#467): фільтр доступу, підрахунок і сторінка — у БД, а не в Python.
    # Раніше: усі рядки в пам'ять + 2 запити на кожне бронювання постачальника (N+1).
    stmt = _visible_bookings(current_user)
    if status_filter:
        stmt = stmt.where(Booking.status == status_filter)

    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = session.exec(
        stmt.order_by(Booking.created_at, Booking.id).offset(params.offset).limit(params.limit)
    ).all()
    info = _load_slot_info(session, rows)
    return page_of([_to_out(b, info.get(b.slot_id)) for b in rows], params, total)


@router.get(
    "/{booking_id}",
    response_model=BookingOut,
    summary="Отримати бронювання за ID",
    description="Повертає деталі бронювання з БД. Чуже бронювання → `403`, неіснуюче → `404`.",
    responses=error_responses(401, 403, 404, 422),
)
def get_booking(
    booking_id: Annotated[UUID, Path(description="ID бронювання")],
    current_user: Annotated[UserOut, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> BookingOut:
    booking = _get_booking_or_404(session, booking_id)
    if not _can_view(session, current_user, booking):
        raise AppError(
            status.HTTP_403_FORBIDDEN, ErrorCode.FORBIDDEN, "Немає доступу до цього бронювання"
        )
    return _to_out(booking, _load_slot_info(session, [booking]).get(booking.slot_id))


# Хто може перевести бронювання в кожен зі статусів і з яких статусів (D-03).
_ALLOWED_ROLE_FOR_STATUS: dict[BookingStatus, Role] = {
    BookingStatus.CONFIRMED: Role.PROVIDER,
    BookingStatus.REJECTED: Role.PROVIDER,
    BookingStatus.CANCELLED: Role.CLIENT,
}
_ALLOWED_FROM: dict[BookingStatus, set[str]] = {
    BookingStatus.CONFIRMED: {BookingStatus.PENDING.value},
    BookingStatus.REJECTED: {BookingStatus.PENDING.value},
    BookingStatus.CANCELLED: {BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value},
}


PATCH_DESCRIPTION = """Змінює статус бронювання (D-03).
Замість окремих `/cancel`, `/confirm`, `/decision`.

| З | В | Хто | Умова | Помилка |
|---|---|---|---|---|
| `Pending` | `Confirmed` | Постачальник | — | `403` чужа кімната або інша роль |
| `Pending` | `Rejected` | Постачальник | `reason` обов'язковий (FR-010) | `422` без причини |
| `Pending`, `Confirmed` | `Cancelled` | Клієнт-власник | за ≥ 2 год | `409` CANCELLATION_TOO_LATE |

Будь-який інший перехід (зокрема в `Pending` або з `Rejected` / `Cancelled`)
-> `409 INVALID_STATUS_TRANSITION`.
Неіснуюче бронювання -> `404`.
"""


def _validate_booking_transition(
    booking: Booking,
    booking_in: BookingUpdate,
    current_user: UserOut,
    session: Session,
) -> None:
    """Перевіряє, чи має користувач право виконати запитаний перехід."""
    allowed_role = _ALLOWED_ROLE_FOR_STATUS.get(booking_in.status)
    if allowed_role is None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.INVALID_STATUS_TRANSITION,
            f"Неможливо перевести бронювання в статус {booking_in.status.value}",
        )

    if current_user.role != allowed_role or not _can_view(session, current_user, booking):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            ErrorCode.FORBIDDEN,
            "Недостатньо прав для цієї зміни статусу",
        )

    allowed_from = _ALLOWED_FROM.get(booking_in.status, set())
    if booking.status.value not in allowed_from:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.INVALID_STATUS_TRANSITION,
            f"Перехід {booking.status.value} → {booking_in.status.value} не дозволений",
        )


def _slot_to_release_on_cancellation(
    session: Session,
    booking: Booking,
    target_status: BookingStatus,
) -> TimeSlot | None:
    """Перевіряє строк скасування та повертає слот, який треба звільнити."""
    if target_status != BookingStatus.CANCELLED:
        return None

    # Блокуємо слот до зміни бронювання: той самий порядок (слот -> бронювання), що й у
    # створенні бронювання та закритті слота (FR-009), тож паралельні запити не дають deadlock.
    try:
        slot = lock_slot(session, booking.slot_id)
    except SlotNotFound:
        raise AppError(
            status.HTTP_404_NOT_FOUND,
            ErrorCode.NOT_FOUND,
            "Слот бронювання не знайдено",
        )

    slot_start = slot.start_time
    # SQLite може повертати datetime без tzinfo; naive-час у БД зберігається в UTC.
    if slot_start.tzinfo is None:
        slot_start = slot_start.replace(tzinfo=timezone.utc)

    if not can_cancel(slot_start, _now()):
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.CANCELLATION_TOO_LATE,
            "Скасувати можна не пізніше ніж за 2 години до початку",
        )
    return slot


def _audit_action_for_status(target_status: BookingStatus) -> AuditAction | None:
    """Повертає тип аудиту для статусів, що потребують журналювання."""
    return {
        BookingStatus.CONFIRMED: AuditAction.BOOKING_CONFIRMED,
        BookingStatus.REJECTED: AuditAction.BOOKING_REJECTED,
        BookingStatus.CANCELLED: AuditAction.BOOKING_CANCELLED,
    }.get(target_status)


def _save_booking_status(
    session: Session,
    booking: Booking,
    target_status: BookingStatus,
    reason: str | None,
    current_user: UserOut,
    slot_to_release: TimeSlot | None,
) -> UserNotification | None:
    """Атомарно оновлює статус, звільняє слот, створює запис аудиту й сповіщення клієнту."""
    booking_id = booking.id
    expected_status = booking.status
    new_values: dict = {"status": DbBookingStatus(target_status.value)}
    if reason:
        new_values["rejection_reason"] = reason

    audit_action = _audit_action_for_status(target_status)
    notification = build_booking_decision_notification(
        session, booking, DbBookingStatus(target_status.value), reason
    )

    try:
        # Compare-and-set захищає від паралельної зміни статусу.
        changed = session.exec(
            update(Booking)
            .where(Booking.id == booking_id, Booking.status == expected_status)
            .values(**new_values)
        ).rowcount
        if changed != 1:
            logger.warning(
                "Concurrent status change of booking %s: expected %s, request wanted %s",
                booking_id,
                expected_status.value,
                target_status.value,
            )
            raise AppError(
                status.HTTP_409_CONFLICT,
                ErrorCode.INVALID_STATUS_TRANSITION,
                "Статус бронювання щойно змінив інший запит. Оновіть дані й спробуйте ще раз.",
            )

        if slot_to_release is not None:
            slot_to_release.is_available = True
            session.add(slot_to_release)

        if audit_action is not None:
            session.add(
                AuditLog(
                    actor_type=ActorType.USER,
                    user_id=UUID(str(current_user.id)),
                    action=audit_action,
                    entity_type=EntityType.BOOKING,
                    entity_id=booking_id,
                    details=reason,
                )
            )

        if notification is not None:
            session.add(notification)

        if target_status in (BookingStatus.CANCELLED, BookingStatus.REJECTED):
            session.exec(
                delete(Notification).where(
                    Notification.booking_id == booking_id,
                    Notification.status == NotificationStatus.PENDING,
                )
            )

        session.commit()
    except Exception:
        session.rollback()
        raise
    return notification


@router.patch(
    "/{booking_id}",
    response_model=BookingOut,
    summary="Змінити статус бронювання",
    description=PATCH_DESCRIPTION,
    responses=error_responses(401, 403, 404, 409, 422),
)
def update_booking(
    booking_id: Annotated[UUID, Path(description="ID бронювання")],
    booking_in: BookingUpdate,
    current_user: Annotated[UserOut, Depends(get_current_user)],
    session: Annotated[Session, Depends(get_session)],
) -> BookingOut:
    booking = _get_booking_or_404(session, booking_id)
    _validate_booking_transition(booking, booking_in, current_user, session)

    slot_to_release = _slot_to_release_on_cancellation(session, booking, booking_in.status)

    notification = _save_booking_status(
        session=session,
        booking=booking,
        target_status=booking_in.status,
        reason=booking_in.reason,
        current_user=current_user,
        slot_to_release=slot_to_release,
    )

    if notification is not None:
        client_user = session.get(User, booking.client_id)
        if client_user is not None:
            subject = (
                "Reserve Flow: бронювання підтверджено"
                if booking_in.status == BookingStatus.CONFIRMED
                else "Reserve Flow: бронювання відхилено"
            )
            notify_user_by_email(
                session,
                to_email=client_user.email,
                subject=subject,
                body=f"{notification.message_ua}\n\n{notification.message_en}",
                entity_id=notification.id,
            )

    session.refresh(booking)
    return _to_out(booking, _load_slot_info(session, [booking]).get(booking.slot_id))


# Використання ШІ: При написанні коду було використано допомогу ШІ Gemini та Claude.
# Код вичитано, відредаговано та затверджено учасниками команди
