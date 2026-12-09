"""FR-009: закриття слота з активним бронюванням потребує додаткового підтвердження.

Без `confirm_cancel_bookings` -> 409 і нічого не змінюється; з підтвердженням слот
закривається, бронювання скасовується з причиною закриття, клієнт отримує сповіщення
у вебінтерфейсі й email, а в журналі дій з'являються `BookingCancelled` і `SlotStatusChanged`.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlmodel import Session, select

from conftest import auth
from mocks import BOOKING_1_ID, SLOT_1_ID, SLOT_2_ID, USER_CLIENT_ID, USER_PROVIDER_ID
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
    UserNotificationType,
)

pytestmark = pytest.mark.req("FR-009", "US-003", "FR-008", "FR-013", "FR-014")

CLIENT = auth("client")
PROVIDER = auth("provider")
SLOT_WITH_BOOKING = f"/api/v1/slots/{SLOT_2_ID}"
CLOSE = {"is_available": False, "closure_reason": "Аварійний ремонт"}
CLOSE_CONFIRMED = {**CLOSE, "confirm_cancel_bookings": True}


@pytest.fixture
def sent_emails(monkeypatch) -> list[dict]:
    sent: list[dict] = []

    def fake_resend(api_key, sender, to_email, subject, body):
        sent.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr("services.email._send_via_resend", fake_resend)
    return sent


def _booking(db_engine) -> Booking:
    with Session(db_engine) as s:
        return s.get(Booking, UUID(BOOKING_1_ID))


def _slot(db_engine) -> TimeSlot:
    with Session(db_engine) as s:
        return s.get(TimeSlot, UUID(SLOT_2_ID))


def test_close_without_confirmation_returns_409_and_changes_nothing(client, db_engine):
    r = client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE)

    assert r.status_code == 409
    error = r.json()["error"]
    assert error["code"] == "ACTIVE_BOOKING_NEEDS_CONFIRMATION"
    assert "confirm_cancel_bookings" in error["message"]
    assert error["details"][0]["field"] == "confirm_cancel_bookings"
    assert error["details"][0]["issue"].endswith(": 1")

    assert _booking(db_engine).status == BookingStatus.PENDING
    assert _slot(db_engine).is_available is True


def test_explicit_false_confirmation_still_returns_409(client):
    r = client.patch(
        SLOT_WITH_BOOKING, headers=PROVIDER, json={**CLOSE, "confirm_cancel_bookings": False}
    )
    assert r.status_code == 409


def test_confirmed_close_cancels_booking_and_closes_slot(client, db_engine, sent_emails):
    r = client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE_CONFIRMED)

    assert r.status_code == 200
    assert r.json()["is_available"] is False
    assert r.json()["closure_reason"] == "Аварійний ремонт"

    booking = _booking(db_engine)
    assert booking.status == BookingStatus.CANCELLED
    assert booking.rejection_reason == "Аварійний ремонт"

    # Клієнт бачить скасування з причиною у своїх бронюваннях
    mine = client.get("/api/v1/bookings", headers=CLIENT).json()["items"]
    cancelled = next(b for b in mine if b["id"] == BOOKING_1_ID)
    assert cancelled["status"] == "Cancelled"
    assert cancelled["reason"] == "Аварійний ремонт"

    # Закритий слот більше не з'являється в пошуку вільних
    free = client.get("/api/v1/slots?limit=50", headers=CLIENT).json()["items"]
    assert SLOT_2_ID not in [s["id"] for s in free]


def test_confirmed_close_notifies_client_in_app_and_by_email(client, sent_emails):
    client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE_CONFIRMED)

    inbox = client.get("/api/v1/notifications", headers=CLIENT).json()["items"]
    assert len(inbox) == 1
    item = inbox[0]
    assert item["event_type"] == "BookingCancelledSlotClosed"
    assert item["booking_id"] == BOOKING_1_ID
    assert "Аудиторія 1-225" in item["message_ua"]
    assert "Аварійний ремонт" in item["message_ua"]
    assert "Room 1-225" in item["message_en"]
    assert "cancelled" in item["message_en"]

    assert len(sent_emails) == 1
    assert sent_emails[0]["to"] == "client@ukma.edu.ua"
    assert "скасовано" in sent_emails[0]["subject"]
    assert "Аварійний ремонт" in sent_emails[0]["body"]


def test_confirmed_close_writes_audit_for_booking_and_slot(client, db_engine, sent_emails):
    client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE_CONFIRMED)

    with Session(db_engine) as s:
        logs = s.exec(select(AuditLog).where(AuditLog.user_id == UUID(USER_PROVIDER_ID))).all()
    actions = {(log.action, str(log.entity_id), log.details) for log in logs}
    assert (AuditAction.BOOKING_CANCELLED, BOOKING_1_ID, "Аварійний ремонт") in actions
    assert (AuditAction.SLOT_STATUS_CHANGED, SLOT_2_ID, "Аварійний ремонт") in actions


def test_confirmed_close_removes_pending_reminder(client, db_engine, sent_emails):
    with Session(db_engine) as s:
        s.add(
            Notification(
                booking_id=UUID(BOOKING_1_ID),
                scheduled_time=datetime.now(timezone.utc) + timedelta(hours=1),
                status=NotificationStatus.PENDING,
            )
        )
        s.commit()

    client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE_CONFIRMED)

    with Session(db_engine) as s:
        reminders = s.exec(
            select(Notification).where(Notification.booking_id == UUID(BOOKING_1_ID))
        ).all()
    assert reminders == []


def test_confirmed_close_respects_disabled_notifications(client, db_engine, sent_emails):
    with Session(db_engine) as s:
        user = s.get(User, UUID(USER_CLIENT_ID))
        user.notifications_enabled = False
        s.add(user)
        s.commit()

    r = client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE_CONFIRMED)

    assert r.status_code == 200
    assert _booking(db_engine).status == BookingStatus.CANCELLED
    with Session(db_engine) as s:
        notes = s.exec(
            select(UserNotification).where(
                UserNotification.event_type == UserNotificationType.BOOKING_CANCELLED_SLOT_CLOSED
            )
        ).all()
    assert notes == []
    assert sent_emails == []


def test_confirmation_on_slot_without_bookings_just_closes_it(client, db_engine, sent_emails):
    r = client.patch(f"/api/v1/slots/{SLOT_1_ID}", headers=PROVIDER, json=CLOSE_CONFIRMED)

    assert r.status_code == 200
    assert r.json()["is_available"] is False
    assert sent_emails == []


def test_already_cancelled_booking_does_not_need_confirmation(client, db_engine):
    with Session(db_engine) as s:
        booking = s.get(Booking, UUID(BOOKING_1_ID))
        booking.status = BookingStatus.CANCELLED
        s.add(booking)
        s.commit()

    r = client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE)
    assert r.status_code == 200


def test_client_cannot_close_slot_even_with_confirmation(client, db_engine):
    r = client.patch(SLOT_WITH_BOOKING, headers=CLIENT, json=CLOSE_CONFIRMED)

    assert r.status_code == 403
    assert _booking(db_engine).status == BookingStatus.PENDING


def test_reopening_slot_ignores_confirmation_flag(client, sent_emails):
    client.patch(SLOT_WITH_BOOKING, headers=PROVIDER, json=CLOSE_CONFIRMED)

    r = client.patch(
        SLOT_WITH_BOOKING,
        headers=PROVIDER,
        json={"is_available": True, "confirm_cancel_bookings": True},
    )
    assert r.status_code == 200
    assert r.json()["is_available"] is True
    assert r.json()["closure_reason"] is None


def test_unknown_slot_uuid_returns_404(client):
    r = client.patch(
        "/api/v1/slots/b2000000-0000-4000-8000-0000000000ff", headers=PROVIDER, json=CLOSE
    )
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_confirmation_flag_documented_in_openapi(client):
    schema = client.get("/openapi.json").json()["components"]["schemas"]["SlotPatchIn"]
    assert schema["properties"]["confirm_cancel_bookings"]["default"] is False


# Використання ШІ: тести підготовано за допомогою Claude Code за FR-009 і TC-008 з rtm.md;
# сценарії й очікувані результати перевірено учасниками команди.
