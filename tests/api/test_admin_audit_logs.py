"""Тести системного журналу аудиту GET /api/v1/admin/audit-logs (FR-013, US-002, FR-002).

Покриває тестові випадки з RTM:
- TC-004: після створення/зміни статусу бронювання та закриття слота в журналі є записи з часовою
  міткою, email виконавця й деталями у спадному порядку часу;
- TC-005: фільтрація за неіснуючим user_id повертає порожню сторінку (200, items=[], total=0);
  комбінуються фільтри action, user_id, entity_type, entity_id і пагінація;
- TC-006: доступ без токена -> 401 UNAUTHORIZED, для Client і Provider -> 403 FORBIDDEN.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from conftest import auth
from mocks import SLOT_1_ID, USER_CLIENT_ID, USER_PROVIDER_ID
from models import ActorType, AuditAction, AuditLog, EntityType

pytestmark = pytest.mark.req("FR-013", "FR-002", "US-002", "SEC-001")

URL = "/api/v1/admin/audit-logs"
CLIENT = auth("client")
PROVIDER = auth("provider")
ADMIN = auth("admin")


# --- TC-006: RBAC (401 без токена, 403 для Client та Provider) ---------------------------


def test_audit_logs_without_token_returns_401(client):
    r = client.get(URL)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("headers", [CLIENT, PROVIDER], ids=["client", "provider"])
def test_audit_logs_forbidden_for_non_admin(client, headers):
    r = client.get(URL, headers=headers)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"


# --- TC-004: запис дій у журнал та перегляд адміністратором ------------------------------


def test_booking_and_slot_actions_recorded_and_visible_to_admin(client):
    # 1. Клієнт створює бронювання на вільний слот -> BookingCreated
    created = client.post(
        "/api/v1/bookings",
        headers=CLIENT,
        json={"slot_id": SLOT_1_ID, "purpose": "Засідання гуртка"},
    )
    assert created.status_code == 201
    booking_id = created.json()["id"]

    # 2. Постачальник відхиляє бронювання з причиною -> BookingRejected
    rejected = client.patch(
        f"/api/v1/bookings/{booking_id}",
        headers=PROVIDER,
        json={"status": "Rejected", "reason": "Аудиторія зайнята заходом кафедри"},
    )
    assert rejected.status_code == 200

    # 3. Постачальник закриває вільний слот -> SlotStatusChanged
    closed = client.patch(
        f"/api/v1/slots/{SLOT_1_ID}",
        headers=PROVIDER,
        json={"is_available": False, "closure_reason": "Плановий ремонт"},
    )
    assert closed.status_code == 200

    # 4. Адміністратор відкриває журнал дій
    r = client.get(URL, headers=ADMIN)
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) >= 3

    actions_by_entity = {(i["action"], i["entity_id"]): i for i in items}
    created_log = actions_by_entity[("BookingCreated", booking_id)]
    rejected_log = actions_by_entity[("BookingRejected", booking_id)]
    slot_log = actions_by_entity[("SlotStatusChanged", SLOT_1_ID)]

    assert created_log["user_id"] == USER_CLIENT_ID
    assert created_log["user_email"] == "client@ukma.edu.ua"
    assert created_log["timestamp"].endswith(("Z", "+00:00"))

    assert rejected_log["user_id"] == USER_PROVIDER_ID
    assert rejected_log["user_email"] == "provider@ukma.edu.ua"
    assert rejected_log["details"] == "Аудиторія зайнята заходом кафедри"

    assert slot_log["entity_type"] == "TimeSlot"
    assert slot_log["details"] == "Плановий ремонт"


# --- TC-005: фільтрація (зокрема неіснуючий user_id) та пагінація ------------------------


def test_filter_by_unknown_user_id_returns_empty_page(client):
    unknown_user = str(uuid4())
    r = client.get(URL, headers=ADMIN, params={"user_id": unknown_user})

    assert r.status_code == 200
    assert r.json() == {
        "items": [],
        "pagination": {"limit": 20, "offset": 0, "total": 0, "has_more": False},
    }


def test_filters_order_system_actor_and_pagination(client, db_engine):
    base = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    target_entity = uuid4()
    with Session(db_engine) as session:
        session.add_all(
            [
                AuditLog(
                    actor_type=ActorType.USER,
                    user_id=UUID(USER_CLIENT_ID),
                    action=AuditAction.BOOKING_CREATED,
                    entity_type=EntityType.BOOKING,
                    entity_id=target_entity,
                    timestamp=base,
                ),
                AuditLog(
                    actor_type=ActorType.USER,
                    user_id=UUID(USER_CLIENT_ID),
                    action=AuditAction.BOOKING_CANCELLED,
                    entity_type=EntityType.BOOKING,
                    entity_id=target_entity,
                    details="Перенесено зустріч",
                    timestamp=base + timedelta(minutes=5),
                ),
                AuditLog(
                    actor_type=ActorType.SYSTEM,
                    user_id=None,
                    action=AuditAction.NOTIFICATION_FAILED,
                    entity_type=EntityType.NOTIFICATION,
                    entity_id=uuid4(),
                    details="SMTP timeout",
                    timestamp=base + timedelta(minutes=10),
                ),
            ]
        )
        session.commit()

    # Найновіший запис (System) іде першим, без user_email
    page1 = client.get(URL, headers=ADMIN, params={"limit": 2, "offset": 0}).json()
    assert page1["pagination"] == {"limit": 2, "offset": 0, "total": 3, "has_more": True}
    assert page1["items"][0]["actor_type"] == "System"
    assert page1["items"][0]["user_id"] is None
    assert page1["items"][0]["user_email"] is None
    assert page1["items"][1]["action"] == "BookingCancelled"

    # Фільтр за user_id + entity_id + action
    filtered = client.get(
        URL,
        headers=ADMIN,
        params={
            "user_id": USER_CLIENT_ID,
            "entity_type": "Booking",
            "entity_id": str(target_entity),
            "action": "BookingCancelled",
        },
    )
    assert filtered.status_code == 200
    body = filtered.json()
    assert body["pagination"]["total"] == 1
    assert body["items"][0]["details"] == "Перенесено зустріч"


# Використання ШІ: тести підготовлено за допомогою ШІ Gemini за сценаріями TC-004..TC-006;
# перевірено та затверджено учасником команди.
