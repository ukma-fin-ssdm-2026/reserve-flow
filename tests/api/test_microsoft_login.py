"""Вхід через Microsoft Entra ID: POST /api/v1/auth/microsoft (FR-001, SEC-001).

Ключі Microsoft замінено тестовою парою RSA: токени підписуються тут, а
entra._signing_key повертає відповідний публічний ключ. Решта перевірок
(алгоритм, aud, iss, tid, строк дії, nonce, домен) — справжні.
"""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlmodel import Session, select

import entra
from models import Role, User
from security import decode_access_token

pytestmark = pytest.mark.req("FR-001", "US-010", "SEC-001")

URL = "/api/v1/auth/microsoft"
CONFIG_URL = "/api/v1/auth/microsoft/config"
CLIENT_ID = "11111111-2222-3333-4444-555555555555"
TENANT = entra.UKMA_TENANT_ID
NONCE = "nonce-0123456789abcdef"

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("ENTRA_CLIENT_ID", CLIENT_ID)
    monkeypatch.delenv("ENTRA_TENANT_ID", raising=False)
    monkeypatch.setattr(entra, "_signing_key", lambda token, config: _KEY.public_key())


def _token(key=_KEY, algorithm="RS256", **overrides) -> str:
    now = int(time.time())
    claims = {
        "aud": CLIENT_ID,
        "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
        "tid": TENANT,
        "iat": now,
        "nbf": now,
        "exp": now + 3600,
        "nonce": NONCE,
        "preferred_username": "Olena.Petrenko@ukma.edu.ua",
        "name": "Олена Петренко",
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=algorithm)


def _login(client, token, nonce=NONCE):
    return client.post(URL, json={"id_token": token, "nonce": nonce})


def test_config_disabled_without_client_id(client, monkeypatch):
    monkeypatch.delenv("ENTRA_CLIENT_ID", raising=False)

    r = client.get(CONFIG_URL)

    assert r.status_code == 200
    assert r.json() == {"enabled": False, "tenant_id": None, "client_id": None}


def test_config_enabled_returns_public_ids(client, enabled):
    r = client.get(CONFIG_URL)

    assert r.json() == {"enabled": True, "tenant_id": TENANT, "client_id": CLIENT_ID}


def test_login_disabled_returns_503(client, monkeypatch):
    monkeypatch.delenv("ENTRA_CLIENT_ID", raising=False)

    r = _login(client, _token())

    assert r.status_code == 503
    assert r.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_first_login_creates_client_with_name_from_token(client, enabled, db_engine):
    r = _login(client, _token())

    assert r.status_code == 200
    body = r.json()
    assert body["user"]["email"] == "olena.petrenko@ukma.edu.ua"
    assert body["user"]["full_name"] == "Олена Петренко"
    assert body["user"]["role"] == "Client"
    assert decode_access_token(body["access_token"])["sub"] == body["user"]["id"]
    with Session(db_engine) as session:
        user = session.exec(select(User).where(User.email == "olena.petrenko@ukma.edu.ua")).one()
        assert user.password_hash == "!no-login"  # pragma: allowlist secret


def test_second_login_reuses_account(client, enabled):
    first = _login(client, _token()).json()["user"]["id"]
    second = _login(client, _token()).json()["user"]["id"]

    assert first == second


def test_existing_account_with_same_email_keeps_role(client, enabled):
    r = _login(client, _token(preferred_username="provider@ukma.edu.ua"))

    assert r.status_code == 200
    assert r.json()["user"]["role"] == "Provider"


def test_token_works_for_protected_endpoints(client, enabled):
    token = _login(client, _token()).json()["access_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert me.status_code == 200
    assert me.json()["email"] == "olena.petrenko@ukma.edu.ua"


def test_name_falls_back_to_given_and_family_name(client, enabled):
    r = _login(client, _token(name=None, given_name="Олена", family_name="Петренко"))

    assert r.json()["user"]["full_name"] == "Олена Петренко"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "another-app"},
        {"tid": "00000000-0000-0000-0000-000000000000"},
        {"iss": "https://login.microsoftonline.com/common/v2.0"},
        {"exp": int(time.time()) - 3600},
        {"nonce": None},
        {"tid": None},
    ],
    ids=["wrong-aud", "wrong-tid", "wrong-iss", "expired", "no-nonce", "no-tid"],
)
def test_invalid_claims_rejected(client, enabled, overrides):
    assert _login(client, _token(**overrides)).status_code == 401


def test_wrong_nonce_rejected(client, enabled):
    assert _login(client, _token(), nonce="another-nonce-0123456789").status_code == 401


def test_token_signed_by_other_key_rejected(client, enabled):
    assert _login(client, _token(key=_OTHER_KEY)).status_code == 401


def test_hs256_token_rejected(client, enabled):
    # Атака «підміна алгоритму»: підпис HS256 будь-яким секретом не приймається.
    forged = _token(key="x" * 32, algorithm="HS256")

    assert _login(client, forged).status_code == 401


def test_garbage_token_rejected(client, enabled):
    assert _login(client, "not-a-jwt").status_code == 401


@pytest.mark.parametrize(
    "email", ["student@gmail.com", "student@ukma.edu.ua.evil.com", "student@sub.ukma.edu.ua"]
)
def test_non_university_email_forbidden(client, enabled, email):
    r = _login(client, _token(preferred_username=email))

    assert r.status_code == 403


def test_blocked_user_forbidden(client, enabled, db_engine):
    with Session(db_engine) as session:
        user = session.exec(select(User).where(User.email == "client@ukma.edu.ua")).one()
        user.is_blocked = True
        session.add(user)
        session.commit()

    r = _login(client, _token(preferred_username="client@ukma.edu.ua"))

    assert r.status_code == 403


def test_microsoft_user_cannot_log_in_with_password(client, enabled):
    _login(client, _token())

    r = client.post(
        "/api/v1/auth/token",
        json={"email": "olena.petrenko@ukma.edu.ua", "password": "!no-login"},
    )

    assert r.status_code == 401


def test_new_user_role_is_never_elevated(client, enabled, db_engine):
    _login(client, _token(roles=["Admin"]))

    with Session(db_engine) as session:
        user = session.exec(select(User).where(User.email == "olena.petrenko@ukma.edu.ua")).one()
        assert user.role == Role.CLIENT


# Використання ШІ: тести написано за допомогою ШІ Claude.
