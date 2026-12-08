"""Спільні фікстури для тестів API."""

import os
import secrets
import sys
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

# Модулі застосунку імпортуються як у uvicorn --app-dir src/api
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "api"))

# Секрет JWT і пароль тестових користувачів генеруються на кожен запуск тестів:
# у репозиторії немає жодного секрету (ADR-003, detect-secrets).
os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(48))
os.environ.setdefault("SEED_USER_PASSWORD", secrets.token_urlsafe(16))
os.environ.setdefault("REMINDER_SCHEDULER_ENABLED", "0")

from db import get_session, make_engine  # noqa: E402
from main import app  # noqa: E402
from mocks import USER_ADMIN_ID, USER_CLIENT_ID, USER_PROVIDER_ID  # noqa: E402
from security import create_access_token  # noqa: E402

# Ключ -> (id, роль) користувача з seed.py
TEST_USERS = {
    "client": (USER_CLIENT_ID, "Client"),
    "provider": (USER_PROVIDER_ID, "Provider"),
    "admin": (USER_ADMIN_ID, "Admin"),
}
from seed import seed  # noqa: E402


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch):
    """Фіксований час для тестів, щоб вони не залежали від дати запуску."""
    import routes.bookings as routes_bookings
    import services.bookings as booking_service
    from mocks import KYIV

    test_now = datetime(2026, 10, 8, 10, 0, tzinfo=KYIV)

    monkeypatch.setattr(routes_bookings, "_now", lambda: test_now)
    monkeypatch.setattr(booking_service, "_now_utc", lambda: test_now)


@pytest.fixture
def db_engine():
    """Чиста БД із seed з mocks.py на кожен тест.
    За замовчуванням SQLite in-memory; TEST_DATABASE_URL — окрема тестова PostgreSQL."""
    engine = make_engine(os.getenv("TEST_DATABASE_URL", "sqlite://"))
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed(session)
    yield engine
    SQLModel.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def override_session(db_engine):
    def _get_session():
        with Session(db_engine) as session:
            yield session

    app.dependency_overrides[get_session] = _get_session
    yield
    app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def client(override_session) -> TestClient:
    return TestClient(app)


def auth(who: str) -> dict[str, str]:
    """Заголовок з JWT тестового користувача ("client", "provider", "admin").
    Будь-який інший рядок передається як є — для перевірки підроблених токенів."""
    token = create_access_token(*TEST_USERS[who]) if who in TEST_USERS else who
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def mock_lock_slot(monkeypatch):
    """Дублер (мок) для lock_slot: обхід відсутності FOR UPDATE у SQLite."""
    try:
        import services.bookings as bs
        from models import TimeSlot

        # Замінюємо lock_slot на звичайний session.get
        monkeypatch.setattr(
            bs, "lock_slot", lambda session, slot_id: session.get(TimeSlot, slot_id)
        )
    except ImportError:
        pass
