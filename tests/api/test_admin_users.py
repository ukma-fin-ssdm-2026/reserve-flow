"""Тести блокування й розблокування користувачів адміністратором (US-008, FR-012).

Покриває тестові випадки з RTM:
- TC-027: адміністратор блокує і розблоковує користувача; поточна сесія (JWT) миттєво
  анулюється, події UserBlocked / UserUnblocked фіксуються в журналі аудиту (FR-013);
- TC-028: спроба заблокувати власний акаунт або іншого адміністратора -> 403 FORBIDDEN
  «Неможливо заблокувати акаунт адміністратора», статус без змін;
- TC-029: доступ до /admin/users мають лише адміністратори (401 без токена, 403 для
  Client/Provider), а заблокований користувач отримує 403 при вході й 401 за старим токеном.
"""

import os
from uuid import UUID, uuid4

import pytest
from sqlmodel import Session

from conftest import auth
from mocks import USER_ADMIN_ID, USER_CLIENT_ID
from models import Role, User

pytestmark = pytest.mark.req("US-008", "FR-012", "FR-001", "FR-002", "FR-013", "SEC-001")

USERS_URL = "/api/v1/admin/users"
CLIENT = auth("client")
PROVIDER = auth("provider")
ADMIN = auth("admin")


# --- TC-029: RBAC для /api/v1/admin/users -------------------------------------------------


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", USERS_URL),
        ("PATCH", f"{USERS_URL}/{USER_CLIENT_ID}"),
    ],
)
def test_admin_users_without_token_returns_401(client, method, url):
    r = client.request(method, url, json={"is_blocked": True})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("headers", [CLIENT, PROVIDER], ids=["client", "provider"])
def test_admin_users_forbidden_for_non_admin(client, headers):
    assert client.get(USERS_URL, headers=headers).status_code == 403
    assert (
        client.patch(
            f"{USERS_URL}/{USER_CLIENT_ID}", headers=headers, json={"is_blocked": True}
        ).status_code
        == 403
    )


# --- TC-027 & TC-029: блокування, анулювання токена, заборона входу, розблокування --------


def test_admin_blocks_and_unblocks_user_with_session_revocation_and_audit(client):
    seed_password = os.environ["SEED_USER_PASSWORD"]

    # 1. Адмін бачить список користувачів із фільтрами
    all_users = client.get(USERS_URL, headers=ADMIN).json()
    assert all_users["pagination"]["total"] == 3
    only_clients = client.get(USERS_URL, headers=ADMIN, params={"role": "Client"}).json()["items"]
    assert [u["id"] for u in only_clients] == [USER_CLIENT_ID]

    # 2. До блокування клієнт успішно користується токеном
    assert client.get("/api/v1/auth/me", headers=CLIENT).status_code == 200

    # 3. Адмін блокує клієнта
    blocked = client.patch(
        f"{USERS_URL}/{USER_CLIENT_ID}",
        headers=ADMIN,
        json={"is_blocked": True, "reason": "Порушення правил бронювання"},
    )
    assert blocked.status_code == 200
    assert blocked.json()["is_blocked"] is True

    # Фільтр is_blocked=true повертає заблокованого клієнта
    blocked_list = client.get(USERS_URL, headers=ADMIN, params={"is_blocked": True}).json()["items"]
    assert [u["id"] for u in blocked_list] == [USER_CLIENT_ID]

    # 4. Поточний JWT клієнта миттєво анулюється (401), а новий вхід дає 403 (TC-029)
    assert client.get("/api/v1/auth/me", headers=CLIENT).status_code == 401
    login_attempt = client.post(
        "/api/v1/auth/token",
        json={"email": "client@ukma.edu.ua", "password": seed_password},
    )
    assert login_attempt.status_code == 403

    # 5. Адмін розблоковує клієнта -> вхід і токен знову працюють
    unblocked = client.patch(
        f"{USERS_URL}/{USER_CLIENT_ID}",
        headers=ADMIN,
        json={"is_blocked": False},
    )
    assert unblocked.status_code == 200
    assert unblocked.json()["is_blocked"] is False
    assert client.get("/api/v1/auth/me", headers=CLIENT).status_code == 200

    # 6. Обидві дії зафіксовані в журналі аудиту (FR-013)
    logs = client.get(
        "/api/v1/admin/audit-logs",
        headers=ADMIN,
        params={"entity_type": "User", "entity_id": USER_CLIENT_ID},
    ).json()["items"]
    assert {entry["action"] for entry in logs} == {"UserBlocked", "UserUnblocked"}


# --- TC-028: неможливо заблокувати себе або іншого адміністратора + 404 -------------------


def test_admin_cannot_block_self_or_another_admin(client, db_engine):
    # Спроба заблокувати власний акаунт
    self_block = client.patch(
        f"{USERS_URL}/{USER_ADMIN_ID}",
        headers=ADMIN,
        json={"is_blocked": True},
    )
    assert self_block.status_code == 403
    assert self_block.json()["error"]["code"] == "FORBIDDEN"
    assert "Неможливо заблокувати акаунт адміністратора" in self_block.json()["error"]["message"]

    # Спроба заблокувати іншого адміністратора
    other_admin_id = UUID("88888888-8888-4888-8888-888888888888")
    with Session(db_engine) as session:
        session.add(
            User(
                id=other_admin_id,
                email="second.admin@ukma.edu.ua",
                full_name="Другий Адмін",
                password_hash="x",
                role=Role.ADMIN,
            )
        )
        session.commit()

    other_block = client.patch(
        f"{USERS_URL}/{other_admin_id}",
        headers=ADMIN,
        json={"is_blocked": True},
    )
    assert other_block.status_code == 403
    assert other_block.json()["error"]["code"] == "FORBIDDEN"

    # Неіснуючий користувач -> 404
    missing = client.patch(f"{USERS_URL}/{uuid4()}", headers=ADMIN, json={"is_blocked": True})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


# Використання ШІ: тести підготовлено за допомогою ШІ Gemini за сценаріями TC-027..TC-029;
# перевірено та затверджено учасником команди.
