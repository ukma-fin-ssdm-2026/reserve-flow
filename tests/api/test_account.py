"""Тести власного акаунта: PATCH /auth/me і POST /auth/me/password (FR-017)."""

import os
import uuid

import pytest
from sqlmodel import Session

from conftest import TEST_USERS, auth
from models import Role, User
import jwt

from security import decode_access_token, password_fingerprint, verify_password

pytestmark = pytest.mark.req("FR-017", "US-009", "SEC-001")

ME_URL = "/api/v1/auth/me"
PASSWORD_URL = "/api/v1/auth/me/password"
TOKEN_URL = "/api/v1/auth/token"
NEW_PASSWORD = "brand-new-pass2"  # pragma: allowlist secret


def _seed_password() -> str:
    return os.environ["SEED_USER_PASSWORD"]


def _user(db_engine, key: str) -> User:
    with Session(db_engine) as s:
        return s.get(User, uuid.UUID(TEST_USERS[key][0]))


# --- GET / PATCH /auth/me ----------------------------------------------------------


def test_me_includes_notifications_setting(client):
    r = client.get(ME_URL, headers=auth("client"))

    assert r.status_code == 200
    assert r.json()["notifications_enabled"] is True


def test_patch_me_changes_full_name(client, db_engine):
    r = client.patch(ME_URL, json={"full_name": "  Нове Ім'я  "}, headers=auth("client"))

    assert r.status_code == 200
    assert r.json()["full_name"] == "Нове Ім'я"
    assert _user(db_engine, "client").full_name == "Нове Ім'я"


def test_patch_me_turns_notifications_off_and_on(client, db_engine):
    off = client.patch(ME_URL, json={"notifications_enabled": False}, headers=auth("client"))
    assert off.status_code == 200
    assert off.json()["notifications_enabled"] is False
    assert _user(db_engine, "client").notifications_enabled is False

    on = client.patch(ME_URL, json={"notifications_enabled": True}, headers=auth("client"))
    assert on.json()["notifications_enabled"] is True


def test_patch_me_keeps_fields_that_were_not_sent(client, db_engine):
    before = _user(db_engine, "provider")

    client.patch(ME_URL, json={"notifications_enabled": False}, headers=auth("provider"))

    after = _user(db_engine, "provider")
    assert after.full_name == before.full_name
    assert after.email == before.email


def test_patch_me_cannot_change_email_or_role(client, db_engine):
    """Зайві поля ігноруються: email і роль через профіль не змінюються."""
    r = client.patch(
        ME_URL,
        json={"full_name": "Клієнт", "email": "hacker@ukma.edu.ua", "role": "Admin"},
        headers=auth("client"),
    )

    assert r.status_code == 200
    user = _user(db_engine, "client")
    assert user.email == "client@ukma.edu.ua"
    assert user.role == Role.CLIENT
    assert r.json()["role"] == "Client"


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({}, id="empty-body"),
        pytest.param({"full_name": " "}, id="blank-name"),
        pytest.param({"full_name": "x" * 101}, id="name-too-long"),
        pytest.param({"notifications_enabled": "maybe"}, id="not-a-bool"),
    ],
)
def test_patch_me_rejects_invalid_data(client, payload):
    r = client.patch(ME_URL, json=payload, headers=auth("client"))

    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_patch_me_requires_token(client):
    r = client.patch(ME_URL, json={"full_name": "Хтось"})

    assert r.status_code == 401


def test_blocked_user_cannot_edit_profile(client, db_engine):
    with Session(db_engine) as s:
        user = s.get(User, uuid.UUID(TEST_USERS["client"][0]))
        user.is_blocked = True
        s.add(user)
        s.commit()

    r = client.patch(ME_URL, json={"full_name": "Обхід"}, headers=auth("client"))

    assert r.status_code == 401


# --- POST /auth/me/password ----------------------------------------------------------


def test_change_password_then_login_with_new_one(client, db_engine):
    r = client.post(
        PASSWORD_URL,
        json={"current_password": _seed_password(), "new_password": NEW_PASSWORD},
        headers=auth("client"),
    )

    assert r.status_code == 200
    assert verify_password(NEW_PASSWORD, _user(db_engine, "client").password_hash)
    old = client.post(TOKEN_URL, json={"email": "client@ukma.edu.ua", "password": _seed_password()})
    new = client.post(TOKEN_URL, json={"email": "client@ukma.edu.ua", "password": NEW_PASSWORD})
    assert old.status_code == 401
    assert new.status_code == 200


def test_wrong_current_password_is_rejected(client, db_engine):
    hash_before = _user(db_engine, "client").password_hash

    r = client.post(
        PASSWORD_URL,
        json={"current_password": "not-my-pass1", "new_password": NEW_PASSWORD},
        headers=auth("client"),
    )

    assert r.status_code == 400
    assert r.json()["error"]["code"] == "INVALID_CURRENT_PASSWORD"
    assert _user(db_engine, "client").password_hash == hash_before


@pytest.mark.parametrize(
    "new_password",
    [
        pytest.param("short1", id="too-short"),
        pytest.param("onlyletters", id="no-digit"),
        pytest.param("123456789", id="no-letter"),
    ],
)
def test_weak_new_password_is_rejected(client, db_engine, new_password):
    hash_before = _user(db_engine, "client").password_hash

    r = client.post(
        PASSWORD_URL,
        json={"current_password": _seed_password(), "new_password": new_password},
        headers=auth("client"),
    )

    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert all(d["field"] == "new_password" for d in error["details"])
    assert _user(db_engine, "client").password_hash == hash_before


def test_change_password_requires_token(client):
    r = client.post(
        PASSWORD_URL,
        json={"current_password": _seed_password(), "new_password": NEW_PASSWORD},
    )

    assert r.status_code == 401


def test_change_password_affects_only_own_account(client, db_engine):
    provider_hash = _user(db_engine, "provider").password_hash

    client.post(
        PASSWORD_URL,
        json={"current_password": _seed_password(), "new_password": NEW_PASSWORD},
        headers=auth("client"),
    )

    assert _user(db_engine, "provider").password_hash == provider_hash


# --- Анулювання токенів після зміни пароля -------------------------------------------


def _login(client, password: str) -> str:
    r = client.post(TOKEN_URL, json={"email": "client@ukma.edu.ua", "password": password})
    assert r.status_code == 200
    return r.json()["access_token"]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_login_token_carries_password_fingerprint_not_hash(client, db_engine):
    token = _login(client, _seed_password())

    claims = decode_access_token(token)
    password_hash = _user(db_engine, "client").password_hash
    assert claims["pwd"] == password_fingerprint(password_hash)
    # Payload JWT читається без ключа: bcrypt-хешу в ньому бути не повинно
    raw = jwt.decode(token, options={"verify_signature": False})
    assert password_hash not in str(raw)


def test_password_change_revokes_all_old_tokens_and_returns_new_one(client):
    laptop = _login(client, _seed_password())
    phone = _login(client, _seed_password())

    r = client.post(
        PASSWORD_URL,
        json={"current_password": _seed_password(), "new_password": NEW_PASSWORD},
        headers=_bearer(laptop),
    )

    assert r.status_code == 200
    new_token = r.json()["access_token"]
    assert r.json()["user"]["email"] == "client@ukma.edu.ua"
    # Старі токени не діють на жодному «пристрої», зокрема той, яким змінювали пароль
    for old in (laptop, phone):
        denied = client.get(ME_URL, headers=_bearer(old))
        assert denied.status_code == 401
        assert "Пароль змінено" in denied.json()["error"]["message"]
    assert client.get(ME_URL, headers=_bearer(new_token)).status_code == 200


def test_failed_password_change_keeps_tokens_valid(client):
    token = _login(client, _seed_password())

    client.post(
        PASSWORD_URL,
        json={"current_password": "not-my-pass1", "new_password": NEW_PASSWORD},
        headers=_bearer(token),
    )

    assert client.get(ME_URL, headers=_bearer(token)).status_code == 200


def test_profile_update_does_not_revoke_token(client):
    token = _login(client, _seed_password())

    client.patch(ME_URL, json={"full_name": "Інше Ім'я"}, headers=_bearer(token))

    assert client.get(ME_URL, headers=_bearer(token)).status_code == 200


def test_tampered_fingerprint_is_rejected(client):
    claims = decode_access_token(_login(client, _seed_password()))
    claims["pwd"] = "0" * 32
    forged = jwt.encode(claims, os.environ["JWT_SECRET"], algorithm="HS256")

    assert client.get(ME_URL, headers=_bearer(forged)).status_code == 401


def test_server_minted_token_without_fingerprint_still_works(client):
    """Токени MCP-сервера й тестів (conftest.auth) не мають pwd і лишаються дійсними."""
    assert "pwd" not in decode_access_token(auth("client")["Authorization"][7:])

    assert client.get(ME_URL, headers=auth("client")).status_code == 200
