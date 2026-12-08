"""Сервіс сповіщень: розрахунок нагадувань (FR-014) і внутрішні сповіщення (US-004, TC-010)."""

from datetime import datetime, timedelta, timezone

from sqlmodel import Session

from mocks import KYIV
from models import (
    Booking,
    BookingStatus,
    Room,
    TimeSlot,
    User,
    UserNotification,
    UserNotificationType,
)

# FR-014: нагадування за N годин до початку. N у вимогах не визначено — тимчасово 24 год.
REMINDER_LEAD = timedelta(hours=24)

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


def _to_kyiv(value: datetime) -> datetime:
    aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    return aware.astimezone(KYIV)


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


# Використання ШІ: функцію внутрішніх сповіщень підготовлено за допомогою ШІ;
# перевірено учасником команди.
