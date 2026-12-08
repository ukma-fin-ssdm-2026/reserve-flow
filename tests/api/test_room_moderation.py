"""Тести подання заявок на додавання/редагування приміщень і модерації адміном (FR-011, US-001).

Покриває тестові випадки з RTM:
- TC-001: постачальник подає запит на нову кімнату (`Pending`), адмін погоджує (`Approved`) ->
  фіксується `approved_by`, створюються слоти, кімната стає доступною для пошуку й бронювання;
- TC-002: адмін відхиляє запит із причиною (`Rejected`) -> кімната не з'являється в пошуку для
  клієнта, а постачальник бачить причину й може відредагувати заявку для повторної модерації;
- TC-003: розмежування ролей (RBAC) — 401 без токена, 403 для невідповідної ролі та чужих кімнат.
"""

from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from conftest import auth
from mocks import ROOM_1_ID, SLOT_1_ID, USER_ADMIN_ID
from models import Role, User
from security import create_access_token

pytestmark = pytest.mark.req("FR-011", "FR-002", "FR-013", "US-001", "SEC-001")

CLIENT = auth("client")
PROVIDER = auth("provider")
ADMIN = auth("admin")

NEW_ROOM = {
    "name_ua": "Аудиторія 4-305",
    "building_ua": "Корпус 4",
    "room_number": "305",
    "capacity": 32,
    "has_projector": True,
    "is_shelter": False,
}


# --- TC-003: RBAC для маршрутів постачальника й адміністратора ----------------------------


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", "/api/v1/rooms"),
        ("POST", "/api/v1/rooms"),
        ("PATCH", f"/api/v1/rooms/{ROOM_1_ID}"),
        ("GET", "/api/v1/admin/rooms"),
        ("PATCH", f"/api/v1/admin/rooms/{ROOM_1_ID}"),
    ],
)
def test_room_moderation_endpoints_require_token(client, method, url):
    r = client.request(method, url, json={})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("headers", [CLIENT, ADMIN], ids=["client", "admin"])
def test_only_provider_can_submit_or_edit_room_requests(client, headers):
    r_post = client.post("/api/v1/rooms", headers=headers, json=NEW_ROOM)
    assert r_post.status_code == 403
    assert r_post.json()["error"]["code"] == "FORBIDDEN"

    r_patch = client.patch(f"/api/v1/rooms/{ROOM_1_ID}", headers=headers, json={"capacity": 50})
    assert r_patch.status_code == 403
    assert r_patch.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize("headers", [CLIENT, PROVIDER], ids=["client", "provider"])
def test_only_admin_can_access_moderation_endpoints(client, headers):
    r_list = client.get("/api/v1/admin/rooms", headers=headers)
    assert r_list.status_code == 403
    assert r_list.json()["error"]["code"] == "FORBIDDEN"

    r_mod = client.patch(
        f"/api/v1/admin/rooms/{ROOM_1_ID}",
        headers=headers,
        json={"moderation_status": "Approved"},
    )
    assert r_mod.status_code == 403
    assert r_mod.json()["error"]["code"] == "FORBIDDEN"


# --- TC-001: подання нової кімнати -> погодження адміном -> публікація і бронювання -------


def test_provider_creates_room_and_admin_approves_making_it_bookable(client):
    # 1. Постачальник подає заявку (name_en формується автоматично з name_ua)
    created = client.post("/api/v1/rooms", headers=PROVIDER, json=NEW_ROOM)
    assert created.status_code == 201
    room = created.json()
    room_id = room["id"]
    assert created.headers["Location"] == f"/api/v1/rooms/{room_id}"
    assert room["moderation_status"] == "Pending"
    assert room["name_en"] == "Room 4-305"
    assert room["building_en"] == "Building 4"
    assert room["approved_by"] is None

    # 2. До погодження клієнт не бачить нову кімнату ні в списку, ні за ID, ні в слотах
    client_rooms = [r["id"] for r in client.get("/api/v1/rooms", headers=CLIENT).json()["items"]]
    assert room_id not in client_rooms
    assert client.get(f"/api/v1/rooms/{room_id}", headers=CLIENT).status_code == 404
    assert client.get(f"/api/v1/slots?room_id={room_id}", headers=CLIENT).json()["items"] == []

    # Постачальник бачить свою заявку зі статусом Pending
    provider_rooms = client.get("/api/v1/rooms?status=Pending", headers=PROVIDER).json()["items"]
    assert [r["id"] for r in provider_rooms] == [room_id]

    # 3. Адмін бачить заявку першою у списку й погоджує її
    admin_list = client.get("/api/v1/admin/rooms", headers=ADMIN).json()["items"]
    assert admin_list[0]["id"] == room_id
    assert admin_list[0]["provider_email"] == "provider@ukma.edu.ua"

    approved = client.patch(
        f"/api/v1/admin/rooms/{room_id}",
        headers=ADMIN,
        json={"moderation_status": "Approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["moderation_status"] == "Approved"
    assert approved.json()["approved_by"] == USER_ADMIN_ID

    # 4. Після погодження кімната має вільні слоти й клієнт успішно бронює один із них
    slots = client.get(f"/api/v1/slots?room_id={room_id}", headers=CLIENT).json()["items"]
    assert len(slots) > 0
    booking = client.post(
        "/api/v1/bookings",
        headers=CLIENT,
        json={"slot_id": slots[0]["id"], "purpose": "Презентація проєкту"},
    )
    assert booking.status_code == 201

    # 5. Обидві дії зафіксовані в системному журналі аудиту (FR-013)
    logs = client.get(
        "/api/v1/admin/audit-logs",
        headers=ADMIN,
        params={"entity_type": "Room", "entity_id": room_id},
    ).json()["items"]
    assert {entry["action"] for entry in logs} == {"RoomRequestSubmitted", "RoomApproved"}


# --- TC-002: відхилення з причиною та повторне подання після редагування ------------------


def test_admin_rejects_room_and_provider_edits_to_resubmit(client):
    created = client.post("/api/v1/rooms", headers=PROVIDER, json=NEW_ROOM)
    room_id = created.json()["id"]

    # Відхилення без причини -> 422
    no_reason = client.patch(
        f"/api/v1/admin/rooms/{room_id}",
        headers=ADMIN,
        json={"moderation_status": "Rejected"},
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "VALIDATION_ERROR"

    # Відхилення з причиною -> 200 Rejected, кімната не з'являється у клієнта
    rejected = client.patch(
        f"/api/v1/admin/rooms/{room_id}",
        headers=ADMIN,
        json={"moderation_status": "Rejected", "reason": "Уточніть місткість і номер за планом"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["moderation_status"] == "Rejected"
    assert rejected.json()["decision_reason"] == "Уточніть місткість і номер за планом"
    assert client.get(f"/api/v1/slots?room_id={room_id}", headers=CLIENT).json()["items"] == []

    # Повторно модерувати вже Rejected кімнату без редагування не можна -> 409
    again = client.patch(
        f"/api/v1/admin/rooms/{room_id}",
        headers=ADMIN,
        json={"moderation_status": "Approved"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "INVALID_STATUS_TRANSITION"

    # Постачальник редагує дані -> статус знову Pending, причина відхилення скидається у виводі
    resubmitted = client.patch(
        f"/api/v1/rooms/{room_id}",
        headers=PROVIDER,
        json={"capacity": 36, "name_en": "Lecture Room 4-305", "is_shelter": True},
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["moderation_status"] == "Pending"
    assert resubmitted.json()["capacity"] == 36
    assert resubmitted.json()["name_en"] == "Lecture Room 4-305"
    assert resubmitted.json()["decision_reason"] is None


# --- Редагування вже опублікованої кімнати, дублікати та граничні випадки -----------------


def test_editing_approved_room_hides_its_slots_until_reapproved(client):
    # Редагуємо ROOM_1 з seed -> вона переходить у Pending
    edited = client.patch(
        f"/api/v1/rooms/{ROOM_1_ID}",
        headers=PROVIDER,
        json={
            "name_ua": "Аудиторія 1-225 (оновлена)",
            "building_ua": "Корпус 1",
            "room_number": "225",
            "has_projector": False,
        },
    )
    assert edited.status_code == 200
    assert edited.json()["moderation_status"] == "Pending"
    assert edited.json()["approved_by"] is None

    # Поки зміни на модерації, слоти ROOM_1 сховані з пошуку і недоступні для нового бронювання
    assert client.get(f"/api/v1/slots?room_id={ROOM_1_ID}", headers=CLIENT).json()["items"] == []
    book_attempt = client.post(
        "/api/v1/bookings",
        headers=CLIENT,
        json={"slot_id": SLOT_1_ID, "purpose": "Спроба до модерації"},
    )
    assert book_attempt.status_code == 409
    assert book_attempt.json()["error"]["code"] == "SLOT_UNAVAILABLE"

    # Адмін погоджує зміни -> слот ROOM_1 знову доступний у пошуку
    reapproved = client.patch(
        f"/api/v1/admin/rooms/{ROOM_1_ID}",
        headers=ADMIN,
        json={"moderation_status": "Approved"},
    )
    assert reapproved.status_code == 200
    slot_ids = [
        s["id"]
        for s in client.get(f"/api/v1/slots?room_id={ROOM_1_ID}", headers=CLIENT).json()["items"]
    ]
    assert SLOT_1_ID in slot_ids


def test_room_duplicates_foreign_owner_and_not_found_errors(client, db_engine):
    # Дублікат існуючої кімнати Корпус 1, ауд. 225 -> 409 ROOM_ALREADY_EXISTS
    dup_create = client.post(
        "/api/v1/rooms",
        headers=PROVIDER,
        json={**NEW_ROOM, "building_ua": "Корпус 1", "room_number": "225"},
    )
    assert dup_create.status_code == 409
    assert dup_create.json()["error"]["code"] == "ROOM_ALREADY_EXISTS"

    # Дублікат під час редагування іншої кімнати (ROOM_2 -> Корпус 1, 225) -> 409
    dup_edit = client.patch(
        "/api/v1/rooms/a1000000-0000-4000-8000-000000000002",
        headers=PROVIDER,
        json={"building_ua": "Корпус 1", "room_number": "225"},
    )
    assert dup_edit.status_code == 409
    assert dup_edit.json()["error"]["code"] == "ROOM_ALREADY_EXISTS"

    # Порожній PATCH -> 422
    empty_patch = client.patch(f"/api/v1/rooms/{ROOM_1_ID}", headers=PROVIDER, json={})
    assert empty_patch.status_code == 422

    # Неіснуюча кімната -> 404 у редагуванні постачальником та модерації адміном
    missing = str(uuid4())
    assert (
        client.patch(
            f"/api/v1/rooms/{missing}", headers=PROVIDER, json={"capacity": 20}
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/admin/rooms/{missing}",
            headers=ADMIN,
            json={"moderation_status": "Approved"},
        ).status_code
        == 404
    )

    # Інший постачальник не може редагувати чужу кімнату -> 403
    other_id = UUID("99999999-9999-4999-8999-999999999999")
    with Session(db_engine) as session:
        session.add(
            User(
                id=other_id,
                email="other.provider@ukma.edu.ua",
                full_name="Інший Постачальник",
                password_hash="x",
                role=Role.PROVIDER,
            )
        )
        session.commit()
    other_headers = {"Authorization": f"Bearer {create_access_token(str(other_id), 'Provider')}"}
    foreign = client.patch(
        f"/api/v1/rooms/{ROOM_1_ID}", headers=other_headers, json={"capacity": 50}
    )
    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "FORBIDDEN"


# Використання ШІ: тести підготовлено за допомогою ШІ Gemini за сценаріями TC-001..TC-003;
# перевірено та затверджено учасником команди.
