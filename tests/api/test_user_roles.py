"""Ролі призначає адміністратор: PATCH /api/v1/admin/users/{id}/role (FR-001, FR-012, TC-019).

Самостійної реєстрації з паролем немає: новий користувач з'являється при першому вході
через Microsoft Entra ID і завжди стає клієнтом. Постачальника чи адміністратора
призначає адміністратор, зміна фіксується в журналі дій (UserRoleChanged, FR-013),
а старий токен користувача одразу перестає діяти.
"""

from uuid import UUID, uuid4

import pytest
from sqlmodel import Session, select

from conftest import auth
from mocks import USER_ADMIN_ID, USER_CLIENT_ID
from models import AuditAction, AuditLog, Role, User
from security import create_access_token

pytestmark = pytest.mark.req("FR-001", "FR-012", "FR-013", "US-010", "SEC-001")

ADMIN = auth("admin")
ME_URL = "/api/v1/auth/me"


def _role_url(user_id) -> str:
    return f"/api/v1/admin/users/{user_id}/role"


def _role_logs(db_engine, user_id) -> list[AuditLog]:
    with Session(db_engine) as s:
        return list(
            s.exec(
                select(AuditLog).where(
                    AuditLog.action == AuditAction.USER_ROLE_CHANGED,
                    AuditLog.entity_id == UUID(str(user_id)),
                )
            ).all()
        )


def test_register_endpoint_is_removed(client):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": "new@ukma.edu.ua", "full_name": "Нова Людина", "password": "strong-pass1"},
    )

    assert r.status_code in (404, 405)


def test_admin_promotes_client_to_provider_and_audit_is_written(client, db_engine):
    r = client.patch(_role_url(USER_CLIENT_ID), json={"role": "Provider"}, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["role"] == "Provider"
    with Session(db_engine) as s:
        assert s.get(User, UUID(USER_CLIENT_ID)).role == Role.PROVIDER
    [entry] = _role_logs(db_engine, USER_CLIENT_ID)
    assert entry.user_id == UUID(USER_ADMIN_ID)
    assert entry.details == "Client -> Provider"


def test_admin_can_demote_provider_to_client(client, db_engine):
    # Постачальник без приміщень; з приміщеннями -> 409 (test_blocked_provider_rooms.py)
    with Session(db_engine) as s:
        provider = User(
            email="roomless.provider@ukma.edu.ua",
            full_name="Постачальник без приміщень",
            password_hash="!no-login",  # pragma: allowlist secret
            role=Role.PROVIDER,
        )
        s.add(provider)
        s.commit()
        provider_id = provider.id

    r = client.patch(_role_url(provider_id), json={"role": "Client"}, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["role"] == "Client"
    assert _role_logs(db_engine, provider_id)[0].details == "Provider -> Client"


def test_admin_can_grant_admin_role(client):
    r = client.patch(_role_url(USER_CLIENT_ID), json={"role": "Admin"}, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["role"] == "Admin"


def test_same_role_is_a_no_op_without_audit(client, db_engine):
    r = client.patch(_role_url(USER_CLIENT_ID), json={"role": "Client"}, headers=ADMIN)

    assert r.status_code == 200
    assert r.json()["role"] == "Client"
    assert _role_logs(db_engine, USER_CLIENT_ID) == []


def test_old_token_stops_working_and_new_login_has_new_role(client):
    old = auth("client")
    assert client.get(ME_URL, headers=old).status_code == 200

    client.patch(_role_url(USER_CLIENT_ID), json={"role": "Provider"}, headers=ADMIN)

    assert client.get(ME_URL, headers=old).status_code == 401
    new = {"Authorization": f"Bearer {create_access_token(USER_CLIENT_ID, 'Provider')}"}
    me = client.get(ME_URL, headers=new)
    assert me.status_code == 200
    assert me.json()["role"] == "Provider"


def test_admin_cannot_change_own_role(client, db_engine):
    r = client.patch(_role_url(USER_ADMIN_ID), json={"role": "Client"}, headers=ADMIN)

    assert r.status_code == 403
    assert r.json()["error"]["code"] == "FORBIDDEN"
    with Session(db_engine) as s:
        assert s.get(User, UUID(USER_ADMIN_ID)).role == Role.ADMIN


def test_admin_cannot_change_another_admin_role(client, db_engine):
    with Session(db_engine) as s:
        other = User(
            email="second.admin@ukma.edu.ua",
            full_name="Другий Адмін",
            password_hash="!no-login",  # pragma: allowlist secret
            role=Role.ADMIN,
        )
        s.add(other)
        s.commit()
        other_id = other.id

    r = client.patch(_role_url(other_id), json={"role": "Client"}, headers=ADMIN)

    assert r.status_code == 403
    assert _role_logs(db_engine, other_id) == []


def test_unknown_user_returns_404(client):
    r = client.patch(_role_url(uuid4()), json={"role": "Provider"}, headers=ADMIN)

    assert r.status_code == 404


@pytest.mark.parametrize("body", [{}, {"role": "Superuser"}, {"role": "admin"}])
def test_invalid_role_returns_422(client, body):
    r = client.patch(_role_url(USER_CLIENT_ID), json=body, headers=ADMIN)

    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(("who", "status"), [(None, 401), ("client", 403), ("provider", 403)])
def test_only_admin_can_change_roles(client, db_engine, who, status):
    headers = auth(who) if who else {}

    r = client.patch(_role_url(USER_CLIENT_ID), json={"role": "Admin"}, headers=headers)

    assert r.status_code == status
    with Session(db_engine) as s:
        assert s.get(User, UUID(USER_CLIENT_ID)).role == Role.CLIENT


def test_role_change_appears_in_audit_log_api(client):
    client.patch(_role_url(USER_CLIENT_ID), json={"role": "Provider"}, headers=ADMIN)

    r = client.get("/api/v1/admin/audit-logs", params={"action": "UserRoleChanged"}, headers=ADMIN)

    assert r.status_code == 200
    [item] = r.json()["items"]
    assert item["entity_id"] == USER_CLIENT_ID
    assert item["details"] == "Client -> Provider"


# Використання ШІ: тести написано за допомогою ШІ Claude.
