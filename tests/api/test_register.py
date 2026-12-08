"""Тести самостійної реєстрації POST /api/v1/auth/register (FR-001, TC-019)."""

import pytest
from sqlmodel import Session, select

from models import Role, User
from security import decode_access_token, verify_password
from services.exceptions import EmailAlreadyUsed
from services.users import register_user

pytestmark = pytest.mark.req("FR-001", "SEC-001")

REGISTER_URL = "/api/v1/auth/register"
TOKEN_URL = "/api/v1/auth/token"
ME_URL = "/api/v1/auth/me"
PASSWORD = "strong-pass1"  # pragma: allowlist secret


def _payload(**overrides) -> dict:
    data = {
        "email": "new.student@ukma.edu.ua",
        "full_name": "Олена Петренко",
        "password": PASSWORD,
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize("role", ["Client", "Provider"])
def test_register_creates_user_with_role_and_returns_token(client, role):
    r = client.post(REGISTER_URL, json=_payload(role=role))

    assert r.status_code == 201
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == role
    assert body["user"]["email"] == "new.student@ukma.edu.ua"
    assert body["user"]["full_name"] == "Олена Петренко"
    claims = decode_access_token(body["access_token"])
    assert claims["sub"] == body["user"]["id"]
    assert claims["role"] == role


def test_register_default_role_is_client(client):
    r = client.post(REGISTER_URL, json=_payload())

    assert r.status_code == 201
    assert r.json()["user"]["role"] == "Client"


def test_registered_user_can_log_in_and_use_token(client):
    token = client.post(REGISTER_URL, json=_payload()).json()["access_token"]

    me = client.get(ME_URL, headers={"Authorization": f"Bearer {token}"})
    login = client.post(TOKEN_URL, json={"email": "new.student@ukma.edu.ua", "password": PASSWORD})

    assert me.status_code == 200
    assert me.json()["email"] == "new.student@ukma.edu.ua"
    assert login.status_code == 200


def test_password_is_stored_only_as_bcrypt_hash(client, db_engine):
    client.post(REGISTER_URL, json=_payload())

    with Session(db_engine) as s:
        user = s.exec(select(User).where(User.email == "new.student@ukma.edu.ua")).one()
    assert user.password_hash != PASSWORD
    assert user.password_hash.startswith("$2")
    assert verify_password(PASSWORD, user.password_hash)
    assert user.is_blocked is False


def test_email_is_stored_lowercase_and_name_trimmed(client):
    r = client.post(
        REGISTER_URL, json=_payload(email="New.Student@UKMA.edu.ua", full_name="  Олена  ")
    )

    assert r.status_code == 201
    assert r.json()["user"]["email"] == "new.student@ukma.edu.ua"
    assert r.json()["user"]["full_name"] == "Олена"


@pytest.mark.parametrize(
    "email",
    [
        pytest.param("client@ukma.edu.ua", id="seeded-user"),
        pytest.param("CLIENT@ukma.edu.ua", id="seeded-user-other-case"),
    ],
)
def test_existing_email_is_rejected_with_409(client, email):
    r = client.post(REGISTER_URL, json=_payload(email=email))

    assert r.status_code == 409
    assert r.json()["error"]["code"] == "EMAIL_ALREADY_USED"


def test_second_registration_with_same_email_is_rejected(client):
    assert client.post(REGISTER_URL, json=_payload()).status_code == 201

    r = client.post(REGISTER_URL, json=_payload(full_name="Інша Людина"))

    assert r.status_code == 409


def test_admin_role_cannot_be_self_assigned(client, db_engine):
    r = client.post(REGISTER_URL, json=_payload(role="Admin"))

    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    with Session(db_engine) as s:
        assert s.exec(select(User).where(User.email == "new.student@ukma.edu.ua")).first() is None


@pytest.mark.parametrize(
    ("password", "issue"),
    [
        pytest.param("abc1", "щонайменше 8 символів", id="too-short"),
        pytest.param("password", "цифру", id="no-digit"),
        pytest.param("12345678", "літеру", id="no-letter"),
        pytest.param("ї" * 36 + "a1", "72 байтів", id="over-72-bytes"),
    ],
)
def test_weak_password_is_rejected_with_details(client, password, issue):
    r = client.post(REGISTER_URL, json=_payload(password=password))

    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert any(d["field"] == "password" and issue in d["issue"] for d in error["details"])


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"email": "not-an-email"}, id="bad-email"),
        pytest.param({"full_name": "   "}, id="blank-name"),
        pytest.param({"full_name": "x" * 101}, id="name-too-long"),
        pytest.param({"role": "Superuser"}, id="unknown-role"),
    ],
)
def test_invalid_fields_are_rejected(client, overrides):
    r = client.post(REGISTER_URL, json=_payload(**overrides))

    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_register_needs_no_token(client):
    # Ендпоінт публічний: без заголовка Authorization не 401
    assert client.post(REGISTER_URL, json=_payload()).status_code == 201


def test_unique_constraint_race_maps_to_email_already_used(db_engine, monkeypatch):
    """Два одночасні запити: перевірка email пройшла в обох, UNIQUE(email) спрацював у другому."""
    import services.users as users

    monkeypatch.setattr(users, "email_exists", lambda session, email: False)
    with Session(db_engine) as s:
        with pytest.raises(EmailAlreadyUsed):
            register_user(
                s,
                email="client@ukma.edu.ua",
                full_name="Дубль",
                password=PASSWORD,
                role=Role.CLIENT,
            )
        # Сесію відкочено: вона придатна до роботи (без PendingRollbackError)
        assert s.exec(select(User)).first() is not None


def test_service_refuses_admin_role(db_engine):
    with Session(db_engine) as s:
        with pytest.raises(ValueError):
            register_user(
                s, email="boss@ukma.edu.ua", full_name="Бос", password=PASSWORD, role=Role.ADMIN
            )


@pytest.mark.parametrize(
    "email",
    [
        pytest.param("provider@gmail.com", id="gmail"),
        pytest.param("provider@notukma.edu.ua", id="suffix-spoof"),
        pytest.param("provider@sub.ukma.edu.ua", id="subdomain"),
    ],
)
def test_provider_registration_requires_ukma_domain(client, db_engine, email):
    r = client.post(REGISTER_URL, json=_payload(email=email, role="Provider"))

    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert any("@ukma.edu.ua" in d["issue"] for d in error["details"])
    with Session(db_engine) as s:
        assert s.exec(select(User).where(User.email == email.lower())).first() is None


def test_client_can_register_with_non_ukma_email_and_provider_is_case_insensitive(client):
    r_client = client.post(REGISTER_URL, json=_payload(email="guest@gmail.com", role="Client"))
    assert r_client.status_code == 201
    assert r_client.json()["user"]["email"] == "guest@gmail.com"

    r_provider = client.post(REGISTER_URL, json=_payload(email="Dean@UKMA.EDU.UA", role="Provider"))
    assert r_provider.status_code == 201
    assert r_provider.json()["user"]["email"] == "dean@ukma.edu.ua"


def test_service_refuses_non_ukma_email_for_provider(db_engine):
    with Session(db_engine) as s:
        with pytest.raises(ValueError, match="@ukma.edu.ua"):
            register_user(
                s,
                email="external@gmail.com",
                full_name="Зовнішній",
                password=PASSWORD,
                role=Role.PROVIDER,
            )
