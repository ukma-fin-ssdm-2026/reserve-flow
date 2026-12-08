"""Приміщення заблокованого постачальника (FR-012, US-008).

Покриває тестові випадки з RTM:
- TC-034: блокування постачальника заморожує його приміщення (немає в пошуку й у списку
  клієнта, нові бронювання -> 409), бронювання `Pending` у них автоматично відхиляються
  зі сповіщенням клієнту, `Confirmed` залишаються чинними; розблокування розморожує;
- TC-035: адміністратор призначає приміщенню іншого постачальника — приміщення
  розморожується, новий постачальник керує його бронюваннями; лише незаблокований
  `Provider` може бути новим відповідальним.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session, select

from conftest import auth
from mocks import (
    BOOKING_1_ID,
    ROOM_1_ID,
    ROOM_2_ID,
    SLOT_1_ID,
    SLOT_5_ID,
    USER_ADMIN_ID,
    USER_CLIENT_ID,
    USER_PROVIDER_ID,
)
from models import AuditAction, AuditLog, Notification, User
from services.bookings import PROVIDER_BLOCKED_REASON

pytestmark = pytest.mark.req("FR-012", "US-008", "FR-003", "FR-005", "FR-013")

CLIENT = auth("client")
PROVIDER = auth("provider")
ADMIN = auth("admin")
SEED_ROOMS = {ROOM_1_ID, ROOM_2_ID}


@pytest.fixture
def sent_emails(monkeypatch) -> list[dict]:
    sent: list[dict] = []

    def fake_resend(api_key, sender, to_email, subject, body):
        sent.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr("services.email._send_via_resend", fake_resend)
    return sent


def _block(client, user_id: str, is_blocked: bool = True):
    r = client.patch(
        f"/api/v1/admin/users/{user_id}",
        headers=ADMIN,
        json={"is_blocked": is_blocked, "reason": "Перевірка скарги"},
    )
    assert r.status_code == 200, r.text
    return r


def _searchable_rooms(client, headers=CLIENT) -> set[str]:
    items = client.get("/api/v1/slots", headers=headers, params={"limit": 100}).json()["items"]
    return {item["room_id"] for item in items}


def _book(client, slot_id: str, headers=CLIENT):
    return client.post(
        "/api/v1/bookings",
        headers=headers,
        json={"slot_id": slot_id, "purpose": "Засідання наукового гуртка"},
    )


def _register_provider(client, email: str = "new.provider@ukma.edu.ua") -> tuple[str, dict]:
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": "Новий Постачальник",
            "password": "Provider123",  # pragma: allowlist secret
            "role": "Provider",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    return body["user"]["id"], {"Authorization": f"Bearer {body['access_token']}"}


# --- TC-034: блокування постачальника заморожує приміщення ------------------------------


def test_blocking_provider_freezes_rooms_and_rejects_only_pending_bookings(
    client, db_engine, sent_emails
):
    # Підготовка: друге бронювання клієнта підтверджено, а BOOKING_1 із seed — Pending.
    confirmed = _book(client, SLOT_5_ID)
    assert confirmed.status_code == 201
    confirmed_id = confirmed.json()["id"]
    assert (
        client.patch(
            f"/api/v1/bookings/{confirmed_id}", headers=PROVIDER, json={"status": "Confirmed"}
        ).status_code
        == 200
    )
    with Session(db_engine) as session:
        reminder = Notification(
            booking_id=UUID(BOOKING_1_ID),
            scheduled_time=datetime.now(timezone.utc) + timedelta(days=1),
        )
        session.add(reminder)
        session.commit()
        reminder_id = reminder.id
    assert _searchable_rooms(client) == SEED_ROOMS
    sent_emails.clear()

    _block(client, USER_PROVIDER_ID)

    # Pending -> Rejected з причиною, зрозумілою клієнту (причина блокування не розкрита)
    pending = client.get(f"/api/v1/bookings/{BOOKING_1_ID}", headers=CLIENT).json()
    assert pending["status"] == "Rejected"
    assert pending["reason"] == PROVIDER_BLOCKED_REASON
    # Confirmed залишається чинним
    still = client.get(f"/api/v1/bookings/{confirmed_id}", headers=CLIENT).json()
    assert still["status"] == "Confirmed"

    # Клієнт отримує внутрішнє сповіщення та email; постачальник — лист про блокування
    inbox = client.get("/api/v1/notifications", headers=CLIENT).json()["items"]
    rejected_notes = [n for n in inbox if n["event_type"] == "BookingRejected"]
    assert [n["booking_id"] for n in rejected_notes] == [BOOKING_1_ID]
    assert PROVIDER_BLOCKED_REASON in rejected_notes[0]["message_ua"]
    assert "Перевірка скарги" not in rejected_notes[0]["message_ua"]
    by_recipient = {e["to"]: e for e in sent_emails}
    assert set(by_recipient) == {"client@ukma.edu.ua", "provider@ukma.edu.ua"}
    assert "відхилено" in by_recipient["client@ukma.edu.ua"]["subject"]
    assert "заблоковано" in by_recipient["provider@ukma.edu.ua"]["subject"]

    with Session(db_engine) as session:
        # Заплановане нагадування для відхиленого бронювання видалено
        assert session.get(Notification, reminder_id) is None
        # Відхилення записано в журнал аудиту від імені адміністратора
        audit = session.exec(
            select(AuditLog).where(
                AuditLog.action == AuditAction.BOOKING_REJECTED,
                AuditLog.entity_id == UUID(BOOKING_1_ID),
            )
        ).one()
        assert str(audit.user_id) == USER_ADMIN_ID
        assert audit.details == PROVIDER_BLOCKED_REASON

    # Приміщення заморожені: немає в пошуку, у списку й деталях для клієнта, бронювати не можна
    assert _searchable_rooms(client) == set()
    assert client.get("/api/v1/rooms", headers=CLIENT).json()["pagination"]["total"] == 0
    assert client.get(f"/api/v1/rooms/{ROOM_1_ID}", headers=CLIENT).status_code == 404
    refused = _book(client, SLOT_1_ID)
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "SLOT_UNAVAILABLE"

    # Адміністратор бачить приміщення з позначкою «постачальника заблоковано»
    admin_rooms = client.get("/api/v1/admin/rooms", headers=ADMIN).json()["items"]
    assert {r["id"]: r["provider_blocked"] for r in admin_rooms} == {
        ROOM_1_ID: True,
        ROOM_2_ID: True,
    }


def test_unblocking_provider_unfreezes_rooms_but_keeps_rejections(client):
    _block(client, USER_PROVIDER_ID)
    assert _searchable_rooms(client) == set()

    _block(client, USER_PROVIDER_ID, is_blocked=False)

    assert _searchable_rooms(client) == SEED_ROOMS
    assert client.get(f"/api/v1/rooms/{ROOM_1_ID}", headers=CLIENT).status_code == 200
    assert _book(client, SLOT_1_ID).status_code == 201
    booking = client.get(f"/api/v1/bookings/{BOOKING_1_ID}", headers=CLIENT).json()
    assert booking["status"] == "Rejected"
    admin_rooms = client.get("/api/v1/admin/rooms", headers=ADMIN).json()["items"]
    assert not any(r["provider_blocked"] for r in admin_rooms)


def test_blocking_client_does_not_touch_bookings(client):
    _block(client, USER_CLIENT_ID)

    booking = client.get(f"/api/v1/bookings/{BOOKING_1_ID}", headers=PROVIDER).json()
    assert booking["status"] == "Pending"
    assert _searchable_rooms(client, headers=ADMIN) == SEED_ROOMS


def test_rejected_client_with_notifications_off_gets_no_message(client, db_engine, sent_emails):
    with Session(db_engine) as session:
        user = session.get(User, UUID(USER_CLIENT_ID))
        user.notifications_enabled = False
        session.add(user)
        session.commit()

    _block(client, USER_PROVIDER_ID)

    booking = client.get(f"/api/v1/bookings/{BOOKING_1_ID}", headers=CLIENT).json()
    assert booking["status"] == "Rejected"
    assert client.get("/api/v1/notifications", headers=CLIENT).json()["items"] == []
    assert [e["to"] for e in sent_emails] == ["provider@ukma.edu.ua"]


# --- TC-035: призначення іншого постачальника розморожує приміщення ---------------------


def test_admin_reassigns_frozen_room_to_another_provider(client, db_engine):
    new_provider_id, new_provider = _register_provider(client)
    _block(client, USER_PROVIDER_ID)

    r = client.patch(
        f"/api/v1/admin/rooms/{ROOM_1_ID}/provider",
        headers=ADMIN,
        json={"provider_id": new_provider_id},
    )
    assert r.status_code == 200, r.text
    room = r.json()
    assert room["provider_id"] == new_provider_id
    assert room["provider_email"] == "new.provider@ukma.edu.ua"
    assert room["provider_blocked"] is False

    # Розморожено лише призначене приміщення
    assert _searchable_rooms(client) == {ROOM_1_ID}
    created = _book(client, SLOT_1_ID)
    assert created.status_code == 201

    # Новий постачальник бачить бронювання приміщення й може їх підтвердити
    new_booking_id = created.json()["id"]
    visible = client.get("/api/v1/bookings", headers=new_provider).json()["items"]
    assert new_booking_id in {b["id"] for b in visible}
    confirmed = client.patch(
        f"/api/v1/bookings/{new_booking_id}", headers=new_provider, json={"status": "Confirmed"}
    )
    assert confirmed.status_code == 200
    assert (
        client.get("/api/v1/rooms?status=Approved", headers=new_provider).json()["items"][0]["id"]
        == ROOM_1_ID
    )

    with Session(db_engine) as session:
        audit = session.exec(
            select(AuditLog).where(AuditLog.action == AuditAction.ROOM_PROVIDER_CHANGED)
        ).one()
        assert str(audit.entity_id) == ROOM_1_ID
        assert str(audit.user_id) == USER_ADMIN_ID
        assert audit.details == "provider@ukma.edu.ua → new.provider@ukma.edu.ua"


def test_reassigning_current_provider_changes_nothing(client, db_engine):
    r = client.patch(
        f"/api/v1/admin/rooms/{ROOM_1_ID}/provider",
        headers=ADMIN,
        json={"provider_id": USER_PROVIDER_ID},
    )
    assert r.status_code == 200
    assert r.json()["provider_id"] == USER_PROVIDER_ID
    with Session(db_engine) as session:
        assert (
            session.exec(
                select(AuditLog).where(AuditLog.action == AuditAction.ROOM_PROVIDER_CHANGED)
            ).first()
            is None
        )


@pytest.mark.parametrize(
    "target",
    ["client", "admin", "blocked_provider", "missing"],
)
def test_new_provider_must_be_active_provider(client, target):
    blocked_id, _ = _register_provider(client, "blocked.provider@ukma.edu.ua")
    _block(client, blocked_id)
    provider_id = {
        "client": USER_CLIENT_ID,
        "admin": USER_ADMIN_ID,
        "blocked_provider": blocked_id,
        "missing": str(uuid4()),
    }[target]

    r = client.patch(
        f"/api/v1/admin/rooms/{ROOM_1_ID}/provider",
        headers=ADMIN,
        json={"provider_id": provider_id},
    )
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "provider_id"
    room = client.get(f"/api/v1/rooms/{ROOM_1_ID}", headers=ADMIN).json()
    assert room["provider_id"] == USER_PROVIDER_ID


def test_reassign_unknown_room_returns_404(client):
    r = client.patch(
        f"/api/v1/admin/rooms/{uuid4()}/provider",
        headers=ADMIN,
        json={"provider_id": USER_PROVIDER_ID},
    )
    assert r.status_code == 404


@pytest.mark.parametrize(
    ("headers", "expected"),
    [({}, 401), (CLIENT, 403), (PROVIDER, 403)],
    ids=["no-token", "client", "provider"],
)
def test_only_admin_can_reassign_room_provider(client, headers, expected):
    r = client.patch(
        f"/api/v1/admin/rooms/{ROOM_1_ID}/provider",
        headers=headers,
        json={"provider_id": USER_PROVIDER_ID},
    )
    assert r.status_code == expected
