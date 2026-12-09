"""Booking Engine Service: створення бронювання в одній транзакції."""

import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from errors import AppError, ErrorCode
from models import (
    ActorType,
    AuditAction,
    AuditLog,
    Booking,
    BookingStatus,
    EntityType,
    ModerationStatus,
    Notification,
    NotificationStatus,
    Room,
    TimeSlot,
    User,
    UserNotification,
)
from services.exceptions import SlotNotFound, SlotUnavailable
from services.notifications import (
    build_booking_decision_notification,
    build_slot_closed_notification,
    compute_reminder_time,
)
from services.rooms import is_provider_blocked, lock_slot
from services.validators import slots_overlap

logger = logging.getLogger(__name__)

ACTIVE_STATUSES = (BookingStatus.PENDING, BookingStatus.CONFIRMED)

# Причину бачить клієнт, тож причина блокування самого постачальника сюди не потрапляє.
PROVIDER_BLOCKED_REASON = "Постачальника приміщення заблоковано адміністратором"


def _as_utc(dt: datetime) -> datetime:
    """Нормалізує datetime до UTC; SQLite може повертати naive-значення."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _now_utc() -> datetime:
    """Повертає поточний час UTC."""
    return datetime.now(timezone.utc)


def create_booking(
    session: Session,
    client_id: UUID,
    slot_id: UUID,
    purpose: str,
    now: datetime | None = None,
) -> Booking:
    """Створює бронювання, сповіщення й запис аудиту в одній транзакції.

    Перевіряє доступність слота, час його початку та перетини з іншими
    активними бронюваннями клієнта.
    """
    current_time = _as_utc(now or _now_utc())

    try:
        # Блокування слота до завершення транзакції.
        slot = lock_slot(session, slot_id)

        if not slot:
            raise SlotNotFound(str(slot_id))

        if not slot.is_available:
            raise SlotUnavailable(str(slot_id))

        room = session.get(Room, slot.room_id)
        if room is None or room.moderation_status != ModerationStatus.APPROVED:
            raise SlotUnavailable(str(slot_id))
        # Приміщення заблокованого постачальника заморожене: нових бронювань немає (FR-012).
        if is_provider_blocked(session, room):
            raise SlotUnavailable(str(slot_id))

        # Не дозволяємо бронювати слот, який уже почався або починається зараз.
        slot_start = _as_utc(slot.start_time)
        if slot_start <= current_time:
            logger.warning(
                "Rejecting booking for slot that has already started: %s",
                slot_id,
            )
            raise AppError(
                status_code=409,
                code=ErrorCode.SLOT_ALREADY_STARTED,
                message="Бронювання неможливе: час початку слота вже настав.",
            )

        # Додаткова перевірка активного бронювання.
        taken = session.exec(
            select(Booking.id)
            .where(
                Booking.slot_id == slot_id,
                col(Booking.status).in_(ACTIVE_STATUSES),
            )
            .limit(1)
        ).first()

        if taken is not None:
            raise SlotUnavailable(str(slot_id))

        # Перевірка перетину з іншими активними бронюваннями клієнта.
        client_active_slots = session.exec(
            select(TimeSlot)
            .join(Booking)
            .where(Booking.client_id == client_id)
            .where(col(Booking.status).in_(ACTIVE_STATUSES))
        ).all()

        for active_slot in client_active_slots:
            if slots_overlap(
                slot.start_time,
                slot.end_time,
                active_slot.start_time,
                active_slot.end_time,
            ):
                raise AppError(
                    status_code=409,
                    code=ErrorCode.CLIENT_SCHEDULE_CONFLICT,
                    message=("Ви вже маєте бронювання на час, " "що перетинається з цим слотом."),
                )

        booking = Booking(
            client_id=client_id,
            slot_id=slot_id,
            status=BookingStatus.PENDING,
            purpose=purpose,
        )
        session.add(booking)
        session.flush()

        reminder_time = compute_reminder_time(slot_start, current_time)
        client = session.get(User, client_id)
        notifications_allowed = client is None or client.notifications_enabled

        if reminder_time is not None and notifications_allowed:
            session.add(
                Notification(
                    booking_id=booking.id,
                    scheduled_time=reminder_time.astimezone(timezone.utc),
                )
            )

        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=client_id,
                action=AuditAction.BOOKING_CREATED,
                entity_type=EntityType.BOOKING,
                entity_id=booking.id,
            )
        )

        session.commit()

    except IntegrityError as exc:
        # Захист від конкурентного створення активного бронювання.
        session.rollback()
        raise SlotUnavailable(str(slot_id)) from exc
    except Exception:
        session.rollback()
        raise

    session.refresh(booking)
    return booking


def reject_pending_bookings_of_provider(
    session: Session, provider_id: UUID, admin_id: UUID
) -> list[UserNotification]:
    """Відхиляє всі бронювання `Pending` у приміщеннях постачальника, якого блокують (FR-012).

    Підтверджені бронювання залишаються чинними: приміщення фізично існує. Для кожного
    відхиленого бронювання — запис аудиту `BookingRejected` від імені адміністратора,
    внутрішнє сповіщення клієнту (якщо він їх не вимкнув) і видалення запланованих нагадувань.
    Не робить commit: викликається всередині транзакції блокування. Повертає створені
    сповіщення, щоб після commit надіслати клієнтам email.
    """
    pending = session.exec(
        select(Booking)
        .join(TimeSlot, TimeSlot.id == Booking.slot_id)
        .join(Room, Room.id == TimeSlot.room_id)
        .where(Room.provider_id == provider_id, Booking.status == BookingStatus.PENDING)
        # Паралельне підтвердження постачальником чекає на блокування рядка й отримує 409.
        .with_for_update(of=Booking)
    ).all()

    notifications: list[UserNotification] = []
    for booking in pending:
        notification = build_booking_decision_notification(
            session, booking, BookingStatus.REJECTED, PROVIDER_BLOCKED_REASON
        )
        booking.status = BookingStatus.REJECTED
        booking.rejection_reason = PROVIDER_BLOCKED_REASON
        session.add(booking)
        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=admin_id,
                action=AuditAction.BOOKING_REJECTED,
                entity_type=EntityType.BOOKING,
                entity_id=booking.id,
                details=PROVIDER_BLOCKED_REASON,
            )
        )
        if notification is not None:
            session.add(notification)
            notifications.append(notification)

    if pending:
        session.exec(
            delete(Notification).where(
                col(Notification.booking_id).in_([b.id for b in pending]),
                Notification.status == NotificationStatus.PENDING,
            )
        )
    return notifications


def find_active_bookings_on_slot(session: Session, slot_id: UUID) -> list[Booking]:
    """Активні (`Pending` / `Confirmed`) бронювання слота з блокуванням рядків до commit.

    Паралельна зміна статусу цих бронювань (підтвердження, скасування клієнтом)
    чекає на блокування, тож закриття слота не перетирає її мовчки.
    """
    return list(
        session.exec(
            select(Booking)
            .where(Booking.slot_id == slot_id, col(Booking.status).in_(ACTIVE_STATUSES))
            .with_for_update()
        ).all()
    )


def cancel_bookings_for_closed_slot(
    session: Session, bookings: list[Booking], provider_id: UUID, reason: str
) -> list[UserNotification]:
    """Скасовує активні бронювання слота, який постачальник закрив після підтвердження (FR-009).

    Для кожного бронювання — статус `Cancelled` з причиною закриття, запис аудиту
    `BookingCancelled` від імені постачальника, внутрішнє сповіщення клієнту (якщо він їх
    не вимкнув) і видалення запланованих нагадувань. Не робить commit: викликається всередині
    транзакції закриття слота. Повертає створені сповіщення, щоб після commit надіслати email.
    """
    notifications: list[UserNotification] = []
    for booking in bookings:
        notification = build_slot_closed_notification(session, booking, reason)
        booking.status = BookingStatus.CANCELLED
        booking.rejection_reason = reason
        session.add(booking)
        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=provider_id,
                action=AuditAction.BOOKING_CANCELLED,
                entity_type=EntityType.BOOKING,
                entity_id=booking.id,
                details=reason,
            )
        )
        if notification is not None:
            session.add(notification)
            notifications.append(notification)

    if bookings:
        session.exec(
            delete(Notification).where(
                col(Notification.booking_id).in_([b.id for b in bookings]),
                Notification.status == NotificationStatus.PENDING,
            )
        )
    return notifications
