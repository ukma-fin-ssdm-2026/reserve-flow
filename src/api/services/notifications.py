"""Сервіс сповіщень: нагадування за N годин (FR-014, US-005), сповіщення статусу (TC-010)
і повторні спроби відправки нагадувань з експоненційною затримкою (FR-015, REL-002)."""

import logging
import os
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select, update

from mocks import KYIV
from models import (
    Booking,
    BookingStatus,
    Notification,
    NotificationStatus,
    Room,
    TimeSlot,
    User,
    UserNotification,
    UserNotificationType,
)
from services.email import is_valid_email_address, notify_user_by_email

logger = logging.getLogger("reserve_flow.notifications")

# FR-014: нагадування за N годин до початку. N у вимогах не визначено — тимчасово 24 год.
REMINDER_LEAD = timedelta(hours=24)

# FR-015, REL-002: після невдалої спроби — щонайменше 3 повторні з експоненційною затримкою
# (за замовчуванням 1, 2, 4 хв). Кожна невдала спроба вже фіксується в AuditLog
# (`NotificationFailed`, services/email.py); після останньої нагадування стає Failed.
MAX_REMINDER_RETRIES = 3
DEFAULT_RETRY_BASE_SECONDS = 60.0


def get_retry_base_seconds() -> float:
    """Базова затримка першої повторної спроби (змінна REMINDER_RETRY_BASE_SECONDS)."""
    try:
        value = float(os.getenv("REMINDER_RETRY_BASE_SECONDS", "") or DEFAULT_RETRY_BASE_SECONDS)
    except ValueError:
        return DEFAULT_RETRY_BASE_SECONDS
    return value if value > 0 else DEFAULT_RETRY_BASE_SECONDS


def retry_delay(retry_number: int, base_seconds: float | None = None) -> timedelta:
    """Затримка перед повторною спробою номер `retry_number` (1, 2, 3…): base · 2^(n-1)."""
    base = get_retry_base_seconds() if base_seconds is None else base_seconds
    return timedelta(seconds=base * 2 ** (retry_number - 1))


_ACTIVE_BOOKING_STATUSES = (BookingStatus.PENDING, BookingStatus.CONFIRMED)

_EVENT_FOR_STATUS: dict[BookingStatus, UserNotificationType] = {
    BookingStatus.CONFIRMED: UserNotificationType.BOOKING_CONFIRMED,
    BookingStatus.REJECTED: UserNotificationType.BOOKING_REJECTED,
}


def compute_reminder_time(slot_start: datetime, now: datetime) -> datetime | None:
    """Обчислює час нагадування (за 24 год до початку).
    Якщо 24 год уже минули, повертає поточний час. Якщо слот почався — None."""
    if now >= slot_start:
        return None
    reminder = slot_start - REMINDER_LEAD
    return max(reminder, now)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _to_kyiv(value: datetime) -> datetime:
    return _as_utc(value).astimezone(KYIV)


def _format_slot_summary(slot: TimeSlot | None, room: Room | None) -> tuple[str, str]:
    if slot is None or room is None:
        return "", ""
    start = _to_kyiv(slot.start_time)
    end = _to_kyiv(slot.end_time)
    when = f"{start.strftime('%d.%m.%Y')}, {start.strftime('%H:%M')}–{end.strftime('%H:%M')}"
    return f": {room.name_ua} ({when})", f": {room.name_en} ({when})"


def build_booking_decision_notification(
    session: Session,
    booking: Booking,
    target_status: BookingStatus,
    reason: str | None = None,
) -> UserNotification | None:
    """Формує внутрішнє сповіщення клієнту після підтвердження/відхилення заявки (TC-010).

    Повертає None, якщо дія не потребує сповіщення клієнту або користувач вимкнув
    сповіщення у своєму профілі (`notifications_enabled = False`, FR-014).
    """
    event_type = _EVENT_FOR_STATUS.get(target_status)
    if event_type is None:
        return None

    client = session.get(User, booking.client_id)
    if client is None or not client.notifications_enabled:
        return None

    slot = session.get(TimeSlot, booking.slot_id)
    room = session.get(Room, slot.room_id) if slot is not None else None
    ua_suffix, en_suffix = _format_slot_summary(slot, room)

    if event_type == UserNotificationType.BOOKING_CONFIRMED:
        msg_ua = f"Ваше бронювання підтверджено{ua_suffix}."
        msg_en = f"Your booking has been confirmed{en_suffix}."
    else:
        reason_ua = f" Причина: {reason}" if reason else ""
        reason_en = f" Reason: {reason}" if reason else ""
        msg_ua = f"Ваше бронювання відхилено{ua_suffix}.{reason_ua}"
        msg_en = f"Your booking has been rejected{en_suffix}.{reason_en}"

    return UserNotification(
        user_id=booking.client_id,
        booking_id=booking.id,
        event_type=event_type,
        message_ua=msg_ua,
        message_en=msg_en,
        is_read=False,
    )


def build_slot_closed_notification(
    session: Session, booking: Booking, reason: str
) -> UserNotification | None:
    """Сповіщення клієнту: бронювання скасовано, бо постачальник закрив слот (FR-009).

    Повертає None, якщо клієнт вимкнув сповіщення (`notifications_enabled = False`, FR-014).
    """
    client = session.get(User, booking.client_id)
    if client is None or not client.notifications_enabled:
        return None

    slot = session.get(TimeSlot, booking.slot_id)
    room = session.get(Room, slot.room_id) if slot is not None else None
    ua_suffix, en_suffix = _format_slot_summary(slot, room)
    return UserNotification(
        user_id=booking.client_id,
        booking_id=booking.id,
        event_type=UserNotificationType.BOOKING_CANCELLED_SLOT_CLOSED,
        message_ua=f"Ваше бронювання скасовано: постачальник закрив слот{ua_suffix}. "
        f"Причина: {reason}",
        message_en=f"Your booking has been cancelled: the provider closed the time slot"
        f"{en_suffix}. Reason: {reason}",
        is_read=False,
    )


def _should_skip_reminder(
    booking: Booking | None,
    slot: TimeSlot | None,
    client: User | None,
    now: datetime,
) -> bool:
    if booking is None or booking.status not in _ACTIVE_BOOKING_STATUSES:
        return True
    if slot is None or _as_utc(slot.start_time) <= now:
        return True
    return client is None or client.is_blocked or not client.notifications_enabled


def _dispatch_single_reminder(session: Session, reminder: Notification, now: datetime) -> bool:
    booking = session.get(Booking, reminder.booking_id)
    slot = session.get(TimeSlot, booking.slot_id) if booking is not None else None
    client = session.get(User, booking.client_id) if booking is not None else None

    if _should_skip_reminder(booking, slot, client, now):
        session.delete(reminder)
        session.commit()
        return False

    # Compare-and-set гарантує відсутність дублікатів при повторному опитуванні.
    claimed = session.exec(
        update(Notification)
        .where(
            Notification.id == reminder.id,
            Notification.status == NotificationStatus.PENDING,
        )
        .values(status=NotificationStatus.SENT)
    ).rowcount
    if claimed != 1:
        session.rollback()
        return False

    room = session.get(Room, slot.room_id)
    ua_suffix, en_suffix = _format_slot_summary(slot, room)
    msg_ua = f"Нагадування про майбутнє бронювання{ua_suffix}."
    msg_en = f"Reminder about your upcoming booking{en_suffix}."

    # Внутрішнє сповіщення — лише під час першої спроби: повторні стосуються тільки email.
    if reminder.retry_count == 0:
        session.add(
            UserNotification(
                user_id=client.id,
                booking_id=booking.id,
                event_type=UserNotificationType.BOOKING_REMINDER,
                message_ua=msg_ua,
                message_en=msg_en,
                is_read=False,
            )
        )
    session.commit()

    if not is_valid_email_address(client.email):
        # Повторна спроба тут не допоможе: адресу треба виправити.
        _finish_failed(session, reminder.id, "некоректна адреса отримувача")
        return True

    delivered = notify_user_by_email(
        session,
        to_email=client.email,
        subject="Reserve Flow: нагадування про бронювання / Booking reminder",
        body=f"{msg_ua}\n\n{msg_en}",
        entity_id=reminder.id,
    )
    if not delivered:
        _schedule_retry_or_fail(session, reminder.id, now)

    return True


def _finish_failed(session: Session, reminder_id, reason: str) -> None:
    db_reminder = session.get(Notification, reminder_id)
    if db_reminder is None:
        return
    db_reminder.status = NotificationStatus.FAILED
    session.add(db_reminder)
    session.commit()
    logger.warning("Нагадування %s не доставлено: %s", reminder_id, reason)


def _schedule_retry_or_fail(session: Session, reminder_id, now: datetime) -> None:
    """FR-015, REL-002: повертає нагадування в чергу з експоненційною затримкою
    або, якщо повторні спроби вичерпано, позначає його Failed."""
    db_reminder = session.get(Notification, reminder_id)
    if db_reminder is None:
        return
    if db_reminder.retry_count >= MAX_REMINDER_RETRIES:
        _finish_failed(session, reminder_id, f"вичерпано {MAX_REMINDER_RETRIES} повторні спроби")
        return
    db_reminder.retry_count += 1
    db_reminder.status = NotificationStatus.PENDING
    db_reminder.scheduled_time = now + retry_delay(db_reminder.retry_count)
    session.add(db_reminder)
    session.commit()
    logger.info(
        "Нагадування %s: повторна спроба %d о %s",
        reminder_id,
        db_reminder.retry_count,
        db_reminder.scheduled_time.isoformat(),
    )


def process_due_reminders(session: Session, now: datetime | None = None) -> int:
    """Обробляє всі нагадування, час відправки яких уже настав (FR-014, US-005, PERF-002).

    Повертає кількість ініційованих нагадувань.
    """
    current_time = _as_utc(now or datetime.now(timezone.utc))
    due = list(
        session.exec(
            select(Notification)
            .where(
                Notification.status == NotificationStatus.PENDING,
                Notification.scheduled_time <= current_time,
            )
            .order_by(Notification.scheduled_time, Notification.id)
        ).all()
    )
    dispatched = 0
    for reminder in due:
        if _dispatch_single_reminder(session, reminder, current_time):
            dispatched += 1
    return dispatched


# Використання ШІ: сервіс сповіщень і нагадувань підготовлено за допомогою ШІ;
# перевірено учасником команди.
