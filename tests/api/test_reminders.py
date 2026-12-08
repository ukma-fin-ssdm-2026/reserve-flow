"""Тести автоматичних нагадувань та фонового планувальника (FR-014, US-005, PERF-002).

Покривають:
- TC-013: нагадування за 24 год (email + внутрішнє сповіщення, без дублів);
- TC-015: при notifications_enabled=False нагадування не генерується й не надсилається;
- скасування/відхилення бронювання або застарілий слот видаляють очікуване нагадування;
- PT-002 (PERF-002): фоновий планувальник ініціює відправку <= 60 с від настання тригера.
"""

import asyncio
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
import pytest
from sqlmodel import Session, select

import main
from conftest import auth
from mocks import ROOM_1_ID, USER_CLIENT_ID
from models import (
    ActorType,
    AuditAction,
    AuditLog,
    Booking,
    Notification,
    NotificationStatus,
    TimeSlot,
    User,
    UserNotification,
    UserNotificationType,
)
from services import bookings as booking_engine
from services.notifications import REMINDER_LEAD, process_due_reminders
from services.scheduler import (
    DEFAULT_POLL_INTERVAL_SECONDS,
    PERF_002_MAX_DELAY_SECONDS,
    get_poll_interval_seconds,
    is_scheduler_enabled,
    run_reminder_cycle,
    run_reminder_scheduler,
)

pytestmark = pytest.mark.req("FR-014", "PERF-002")

CLIENT_ID = UUID(USER_CLIENT_ID)
CLIENT = auth("client")
PROVIDER = auth("provider")


def _make_future_slot(session: Session, start: datetime) -> TimeSlot:
    slot = TimeSlot(
        room_id=UUID(ROOM_1_ID),
        start_time=start,
        end_time=start + timedelta(hours=1, minutes=20),
        is_available=True,
    )
    session.add(slot)
    session.commit()
    session.refresh(slot)
    return slot


def test_tc013_due_reminder_sends_email_and_in_app_without_duplicates(db_engine, monkeypatch):
    sent: list[dict] = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr(
        "services.email._send_via_resend",
        lambda _k, _s, to, subj, body: sent.append({"to": to, "subject": subj, "body": body}),
    )

    now = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    slot_start = now + timedelta(hours=48)

    with Session(db_engine) as s:
        slot = _make_future_slot(s, slot_start)
        booking = booking_engine.create_booking(s, CLIENT_ID, slot.id, "Консультація", now=now)

        # За 25 год до початку тригер (24 год) ще не настав
        assert process_due_reminders(s, now=slot_start - timedelta(hours=25)) == 0
        assert sent == []

        # У момент тригера (24 год до початку) нагадування надсилається
        assert process_due_reminders(s, now=slot_start - REMINDER_LEAD) == 1
        assert len(sent) == 1
        assert sent[0]["to"] == "client@ukma.edu.ua"
        assert "Нагадування" in sent[0]["body"]
        assert "Reminder" in sent[0]["body"]

        reminder = s.exec(select(Notification).where(Notification.booking_id == booking.id)).one()
        assert reminder.status == NotificationStatus.SENT

        in_app = s.exec(
            select(UserNotification).where(
                UserNotification.booking_id == booking.id,
                UserNotification.event_type == UserNotificationType.BOOKING_REMINDER,
            )
        ).all()
        assert len(in_app) == 1
        assert "Нагадування" in in_app[0].message_ua
        assert "Reminder" in in_app[0].message_en

        # Повторний прохід не створює дублів
        assert process_due_reminders(s, now=slot_start - timedelta(hours=23)) == 0
        assert len(sent) == 1


def test_tc015_disabled_notifications_skips_creation_and_delivery(db_engine, monkeypatch):
    sent: list[dict] = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr(
        "services.email._send_via_resend",
        lambda _k, _s, to, subj, body: sent.append({"to": to, "subject": subj, "body": body}),
    )

    now = datetime(2026, 11, 2, 10, 0, tzinfo=timezone.utc)

    # Випадок 1: notifications_enabled = False під час бронювання -> Notification не створюється
    with Session(db_engine) as s:
        user = s.get(User, CLIENT_ID)
        user.notifications_enabled = False
        s.add(user)
        s.commit()

        slot1 = _make_future_slot(s, now + timedelta(hours=30))
        booking1 = booking_engine.create_booking(s, CLIENT_ID, slot1.id, "Тест", now=now)
        assert (
            s.exec(select(Notification).where(Notification.booking_id == booking1.id)).first()
            is None
        )

        # Випадок 2: увімкнено під час бронювання, але вимкнено до тригера -> доставка пропускається
        user.notifications_enabled = True
        s.add(user)
        s.commit()

        slot2 = _make_future_slot(s, now + timedelta(hours=40))
        booking2 = booking_engine.create_booking(s, CLIENT_ID, slot2.id, "Тест 2", now=now)
        assert (
            s.exec(select(Notification).where(Notification.booking_id == booking2.id)).first()
            is not None
        )

        user.notifications_enabled = False
        s.add(user)
        s.commit()

        assert process_due_reminders(s, now=now + timedelta(hours=20)) == 0
        assert sent == []
        assert (
            s.exec(select(Notification).where(Notification.booking_id == booking2.id)).first()
            is None
        )


def test_cancelled_rejected_and_expired_bookings_do_not_send_reminders(
    client, db_engine, monkeypatch
):
    sent: list[dict] = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr(
        "services.email._send_via_resend",
        lambda _k, _s, to, subj, body: sent.append({"to": to}),
    )

    now = datetime(2026, 10, 8, 10, 0, tzinfo=timezone.utc)

    with Session(db_engine) as s:
        slot_cancel = _make_future_slot(s, now + timedelta(hours=30))
        slot_reject = _make_future_slot(s, now + timedelta(hours=34))
        slot_past = _make_future_slot(s, now + timedelta(hours=38))
        b_cancel = booking_engine.create_booking(s, CLIENT_ID, slot_cancel.id, "A", now=now)
        b_reject = booking_engine.create_booking(s, CLIENT_ID, slot_reject.id, "B", now=now)
        b_past = booking_engine.create_booking(s, CLIENT_ID, slot_past.id, "C", now=now)
        b_cancel_id, b_reject_id, b_past_id = b_cancel.id, b_reject.id, b_past.id

    # Скасування клієнтом прибирає заплановане нагадування
    assert (
        client.patch(
            f"/api/v1/bookings/{b_cancel_id}",
            headers=CLIENT,
            json={"status": "Cancelled"},
        ).status_code
        == 200
    )
    # Відхилення постачальником також прибирає заплановане нагадування
    assert (
        client.patch(
            f"/api/v1/bookings/{b_reject_id}",
            headers=PROVIDER,
            json={"status": "Rejected", "reason": "Ремонт аудиторії"},
        ).status_code
        == 200
    )

    # Скидаємо лист про відхилення (TC-010): нижче перевіряємо саме відсутність нагадувань
    sent.clear()

    with Session(db_engine) as s:
        assert (
            s.exec(select(Notification).where(Notification.booking_id == b_cancel_id)).first()
            is None
        )
        assert (
            s.exec(select(Notification).where(Notification.booking_id == b_reject_id)).first()
            is None
        )
        # Якщо слот уже почався на момент запуску планувальника -> нагадування видаляється
        assert process_due_reminders(s, now=now + timedelta(hours=39)) == 0
        assert (
            s.exec(select(Notification).where(Notification.booking_id == b_past_id)).first() is None
        )
    assert sent == []


def test_reminder_email_failure_schedules_retry_and_logs_audit(db_engine, monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret

    def boom(*_args, **_kwargs):
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr("services.email._send_via_resend", boom)

    now = datetime(2026, 11, 3, 10, 0, tzinfo=timezone.utc)
    slot_start = now + timedelta(hours=10)

    with Session(db_engine) as s:
        slot = _make_future_slot(s, slot_start)
        booking = booking_engine.create_booking(s, CLIENT_ID, slot.id, "Тест", now=now)

        assert process_due_reminders(s, now=now + timedelta(minutes=1)) == 1

        # FR-015: невдала спроба -> повторна через 1 хв (детально — test_reminder_retry.py)
        reminder = s.exec(select(Notification).where(Notification.booking_id == booking.id)).one()
        assert reminder.status == NotificationStatus.PENDING
        assert reminder.retry_count == 1

        audit = s.exec(
            select(AuditLog).where(
                AuditLog.actor_type == ActorType.SYSTEM,
                AuditLog.action == AuditAction.NOTIFICATION_FAILED,
                AuditLog.entity_id == reminder.id,
            )
        ).first()
        assert audit is not None


def test_pt002_background_scheduler_initiates_reminder_within_60s(db_engine, monkeypatch):
    """PT-002 (PERF-002): фоновий планувальник ініціює відправку <= 60 с від тригера."""
    assert DEFAULT_POLL_INTERVAL_SECONDS <= 30.0
    assert DEFAULT_POLL_INTERVAL_SECONDS < PERF_002_MAX_DELAY_SECONDS

    delivered_at: list[float] = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr(
        "services.email._send_via_resend",
        lambda *_args: delivered_at.append(time.monotonic()),
    )

    # Бронювання через 12 год від реального часу -> тригер уже настав (scheduled_time <= now)
    real_now = datetime.now(timezone.utc)
    with Session(db_engine) as s:
        slot = _make_future_slot(s, real_now + timedelta(hours=12))
        booking = booking_engine.create_booking(s, CLIENT_ID, slot.id, "PT-002", now=real_now)
        booking_id = booking.id

    trigger_time = time.monotonic()

    async def _run():
        async with run_reminder_scheduler(poll_interval=0.05, engine=db_engine, enabled=True):
            deadline = time.monotonic() + 5.0
            while not delivered_at and time.monotonic() < deadline:
                await asyncio.sleep(0.02)

    asyncio.run(_run())

    assert len(delivered_at) == 1
    elapsed = delivered_at[0] - trigger_time
    assert elapsed <= PERF_002_MAX_DELAY_SECONDS

    with Session(db_engine) as s:
        reminder = s.exec(select(Notification).where(Notification.booking_id == booking_id)).one()
        assert reminder.status == NotificationStatus.SENT
        # Перевірка, що бронювання лишилось без змін
        assert s.get(Booking, booking_id) is not None


def test_scheduler_config_resilience_and_lifespan(monkeypatch):
    monkeypatch.delenv("REMINDER_POLL_INTERVAL_SECONDS", raising=False)
    assert get_poll_interval_seconds() == DEFAULT_POLL_INTERVAL_SECONDS

    monkeypatch.setenv("REMINDER_POLL_INTERVAL_SECONDS", "15")
    assert get_poll_interval_seconds() == 15.0

    monkeypatch.setenv("REMINDER_POLL_INTERVAL_SECONDS", "invalid")
    assert get_poll_interval_seconds() == DEFAULT_POLL_INTERVAL_SECONDS

    monkeypatch.setenv("REMINDER_POLL_INTERVAL_SECONDS", "-5")
    assert get_poll_interval_seconds() == DEFAULT_POLL_INTERVAL_SECONDS

    monkeypatch.setenv("REMINDER_SCHEDULER_ENABLED", "1")
    assert is_scheduler_enabled() is True
    monkeypatch.setenv("REMINDER_SCHEDULER_ENABLED", "false")
    assert is_scheduler_enabled() is False

    # Збій БД у фоновому проході не ламає планувальник
    monkeypatch.setattr(
        "services.scheduler.get_engine",
        lambda: (_ for _ in ()).throw(RuntimeError("db down")),
    )
    assert run_reminder_cycle() == 0

    # Перевірка інтеграції в main.lifespan з увімкненим планувальником
    ticks: list[int] = []
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
    monkeypatch.setenv("EXPORT_OPENAPI", "0")
    monkeypatch.setenv("REMINDER_SCHEDULER_ENABLED", "1")
    monkeypatch.setenv("REMINDER_POLL_INTERVAL_SECONDS", "0.05")
    monkeypatch.setattr("services.scheduler.run_reminder_cycle", lambda _eng=None: ticks.append(1))

    async def _boot():
        async with main.lifespan(main.app):
            await asyncio.sleep(0.08)

    asyncio.run(_boot())
    assert len(ticks) >= 1


# Використання ШІ: тести нагадувань і PERF-002 підготовлено за допомогою ШІ Gemini;
# перевірено учасником команди.
