"""Повторні спроби відправки нагадувань (FR-015, REL-002, TC-014, RT-002).

Після невдалої спроби нагадування повертається в чергу з експоненційною затримкою
(1, 2, 4 хв); кожна помилка фіксується в AuditLog (`NotificationFailed`); після 3
повторних спроб нагадування стає Failed. Внутрішнє сповіщення створюється один раз.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
import pytest
from sqlmodel import Session, func, select

from mocks import ROOM_1_ID, USER_CLIENT_ID
from models import (
    AuditAction,
    AuditLog,
    Booking,
    BookingStatus,
    Notification,
    NotificationStatus,
    TimeSlot,
    User,
    UserNotification,
)
from services import bookings as booking_engine
from services.notifications import (
    DEFAULT_RETRY_BASE_SECONDS,
    MAX_REMINDER_RETRIES,
    get_retry_base_seconds,
    process_due_reminders,
    retry_delay,
)

pytestmark = pytest.mark.req("FR-015", "REL-002", "FR-014")

CLIENT_ID = UUID(USER_CLIENT_ID)
NOW = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)


class FlakySender:
    """Імітує Resend: перші `failures` викликів для кожного отримувача — таймаут."""

    def __init__(self, failures: int):
        self.failures = failures
        self.calls: dict[str, int] = {}
        self.delivered: list[str] = []

    def __call__(self, _key, _sender, to_email, _subject, _body):
        n = self.calls.get(to_email, 0) + 1
        self.calls[to_email] = n
        if n <= self.failures:
            raise httpx.ConnectTimeout("timeout")
        self.delivered.append(to_email)


@pytest.fixture
def sender(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.delenv("REMINDER_RETRY_BASE_SECONDS", raising=False)

    def install(failures: int) -> FlakySender:
        fake = FlakySender(failures)
        monkeypatch.setattr("services.email._send_via_resend", fake)
        return fake

    return install


def _book(session: Session, start: datetime, client_id: UUID = CLIENT_ID) -> Booking:
    slot = TimeSlot(
        room_id=UUID(ROOM_1_ID),
        start_time=start,
        end_time=start + timedelta(hours=1),
        is_available=True,
    )
    session.add(slot)
    session.commit()
    return booking_engine.create_booking(session, client_id, slot.id, "Тест", now=NOW)


def _reminder(session: Session, booking: Booking) -> Notification:
    reminder = session.exec(select(Notification).where(Notification.booking_id == booking.id)).one()
    session.refresh(reminder)
    return reminder


def _failures_logged(session: Session, reminder: Notification) -> int:
    return session.exec(
        select(func.count()).where(
            AuditLog.action == AuditAction.NOTIFICATION_FAILED,
            AuditLog.entity_id == reminder.id,
        )
    ).one()


def test_retry_delays_grow_exponentially():
    assert MAX_REMINDER_RETRIES >= 3  # REL-002: не менше 3 повторних спроб
    assert [retry_delay(n, 60) for n in (1, 2, 3)] == [
        timedelta(minutes=1),
        timedelta(minutes=2),
        timedelta(minutes=4),
    ]


@pytest.mark.parametrize("raw", ["", "abc", "-5", "0"])
def test_invalid_retry_base_falls_back_to_default(monkeypatch, raw):
    monkeypatch.setenv("REMINDER_RETRY_BASE_SECONDS", raw)

    assert get_retry_base_seconds() == DEFAULT_RETRY_BASE_SECONDS


def test_tc014_failed_attempt_is_logged_and_retried_after_delay(db_engine, sender):
    fake = sender(failures=1)
    with Session(db_engine) as s:
        booking = _book(s, NOW + timedelta(hours=10))

        assert process_due_reminders(s, now=NOW) == 1
        reminder = _reminder(s, booking)
        assert reminder.status == NotificationStatus.PENDING
        assert reminder.retry_count == 1
        assert _failures_logged(s, reminder) == 1

        # До настання затримки (1 хв) повторної спроби немає
        assert process_due_reminders(s, now=NOW + timedelta(seconds=59)) == 0
        assert fake.delivered == []

        assert process_due_reminders(s, now=NOW + timedelta(minutes=1)) == 1
        reminder = _reminder(s, booking)
        assert reminder.status == NotificationStatus.SENT
        assert fake.delivered == ["client@ukma.edu.ua"]

        # Внутрішнє сповіщення створено лише раз, попри дві спроби
        in_app = s.exec(select(func.count()).where(UserNotification.booking_id == booking.id)).one()
        assert in_app == 1


def test_gives_up_after_max_retries_with_growing_delays(db_engine, sender):
    fake = sender(failures=100)
    with Session(db_engine) as s:
        booking = _book(s, NOW + timedelta(hours=10))
        moment = NOW
        expected_waits = [timedelta(minutes=m) for m in (1, 2, 4)]

        assert process_due_reminders(s, now=moment) == 1
        for retry_number, wait in enumerate(expected_waits, start=1):
            reminder = _reminder(s, booking)
            assert reminder.status == NotificationStatus.PENDING
            assert reminder.retry_count == retry_number
            scheduled = reminder.scheduled_time.replace(tzinfo=timezone.utc)
            assert scheduled == moment + wait
            moment = scheduled
            assert process_due_reminders(s, now=moment) == 1

        reminder = _reminder(s, booking)
        assert reminder.status == NotificationStatus.FAILED
        assert reminder.retry_count == MAX_REMINDER_RETRIES
        assert fake.calls["client@ukma.edu.ua"] == 1 + MAX_REMINDER_RETRIES
        assert _failures_logged(s, reminder) == 1 + MAX_REMINDER_RETRIES

        # Failed більше не обробляється
        assert process_due_reminders(s, now=moment + timedelta(hours=1)) == 0


def test_cancelled_booking_stops_retries(db_engine, sender):
    fake = sender(failures=100)
    with Session(db_engine) as s:
        booking = _book(s, NOW + timedelta(hours=10))
        assert process_due_reminders(s, now=NOW) == 1

        booking.status = BookingStatus.CANCELLED
        s.add(booking)
        s.commit()

        assert process_due_reminders(s, now=NOW + timedelta(minutes=5)) == 0
        assert (
            s.exec(select(Notification).where(Notification.booking_id == booking.id)).first()
            is None
        )
        assert fake.calls["client@ukma.edu.ua"] == 1


def test_invalid_recipient_fails_without_retries(db_engine, sender):
    fake = sender(failures=0)
    with Session(db_engine) as s:
        booking = _book(s, NOW + timedelta(hours=10))
        client = s.get(User, CLIENT_ID)
        client.email = "broken address"
        s.add(client)
        s.commit()

        assert process_due_reminders(s, now=NOW) == 1

        reminder = _reminder(s, booking)
        assert reminder.status == NotificationStatus.FAILED
        assert reminder.retry_count == 0
        assert fake.calls == {}


def test_rt002_transient_errors_still_deliver_at_least_99_percent(db_engine, sender):
    """RT-002: 100 нагадувань, кожне з двома тимчасовими помилками поспіль -> >= 99 доставлено."""
    fake = sender(failures=2)
    with Session(db_engine) as s:
        for i in range(100):
            user = User(
                email=f"student{i}@ukma.edu.ua",
                full_name=f"Студент {i}",
                password_hash="!no-login",  # pragma: allowlist secret
                role="Client",
            )
            s.add(user)
            s.commit()
            _book(s, NOW + timedelta(hours=10, minutes=2 * i), client_id=user.id)

        moment = NOW
        for _ in range(MAX_REMINDER_RETRIES + 1):
            process_due_reminders(s, now=moment)
            moment += timedelta(minutes=10)

        sent = s.exec(
            select(func.count()).where(
                Notification.status == NotificationStatus.SENT,
                Notification.booking_id.in_(select(Booking.id).where(Booking.purpose == "Тест")),
            )
        ).one()

    assert len(fake.delivered) == 100
    assert sent >= 99


# Використання ШІ: тести написано за допомогою ШІ Claude.
