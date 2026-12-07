"""Модульні тести для rooms.py та slots.py за патерном AAA."""

from datetime import datetime, time, timezone

import pytest
from uuid import UUID, uuid4
from unittest.mock import MagicMock

from sqlalchemy.dialects import postgresql, sqlite
from routes.slots import (
    _apply_time_filters,
    _free_slots_query,
    _slot_to_out,
    _to_kyiv,
    search_slots,
)
from services.rooms import lock_slot
from services.exceptions import SlotNotFound
from errors import AppError
from models import TimeSlot
from schemas.common import PaginationParams
from sqlmodel import Session

pytestmark = pytest.mark.req("FR-003", "FR-005")


# --- 1. lock_slot: реальні запити до БД замість моків ---
def test_lock_slot_returns_existing_slot(db_engine):
    with Session(db_engine) as session:
        # Використовуємо валідний ID слота з тестової БД (FREE_1)
        slot_id = UUID("b2000000-0000-4000-8000-000000000001")
        slot = lock_slot(session, slot_id)
        assert slot is not None
        assert slot.id == slot_id


def test_lock_slot_not_found_raises(db_engine):
    with Session(db_engine) as session:
        fake_id = uuid4()
        with pytest.raises(SlotNotFound):
            lock_slot(session, fake_id)


# --- 2. _to_kyiv: UTC → Київ, перехід літнього/зимового часу ---
@pytest.mark.parametrize(
    "utc_dt, expected_hour",
    [
        (datetime(2026, 1, 15, 10, 0, tzinfo=timezone.utc), 12),  # Зимовий час (UTC+2)
        (datetime(2026, 7, 15, 10, 0, tzinfo=timezone.utc), 13),  # Літній час (UTC+3)
        (datetime(2026, 1, 15, 10, 0), 12),  # Naive datetime (SQLite) — вважаємо UTC
    ],
)
def test_to_kyiv_converts_correctly(utc_dt, expected_hour):
    # Act
    kyiv_dt = _to_kyiv(utc_dt)

    # Assert
    assert kyiv_dt.hour == expected_hour


# --- 3. _slot_to_out: перевірка конвертації моделі ---
def test_slot_to_out_mapping():
    # Arrange
    slot = TimeSlot(
        id=uuid4(),
        room_id=uuid4(),
        start_time=datetime(2026, 10, 15, 10, 0, tzinfo=timezone.utc),
        end_time=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
        is_available=True,
    )

    # Act
    out = _slot_to_out(slot)

    # Assert
    assert out.id == slot.id
    assert out.is_available is True
    # Перевіряємо, що _to_kyiv застосувався (10:00 UTC у жовтні = 13:00 Київ)
    assert out.start_time.hour == 13


# --- 4. Фільтри search_slots: from == to та порожній діапазон ---
@pytest.mark.parametrize(
    "start_t, end_t",
    [
        (time(14, 0), time(14, 0)),  # from == to
        (time(15, 0), time(14, 0)),  # end < start (порожній/некоректний діапазон)
    ],
)
def test_search_slots_invalid_time_range_raises_422(start_t, end_t):
    # Arrange
    session_mock = MagicMock()
    params = PaginationParams(limit=10, offset=0)

    # Act & Assert: обробник синхронний (Лаб 9, знахідка #1), викликаємо напряму
    with pytest.raises(AppError) as exc_info:
        search_slots(
            session=session_mock,
            room_id=None,
            search_date=None,
            start=start_t,
            end=end_t,
            capacity=None,
            has_projector=None,
            is_shelter=None,
            building=None,
            params=params,
        )
    assert exc_info.value.status_code == 422


# --- 5. Фільтри search_slots: Межа сторінки пагінації ---
def test_search_slots_pagination_bounds(db_engine):
    # Arrange
    params = PaginationParams(limit=10, offset=990)  # сторінка далеко за межами даних

    # Act
    with Session(db_engine) as session:
        result = search_slots(
            session=session,
            room_id=None,
            search_date=None,
            start=None,
            end=None,
            capacity=None,
            has_projector=None,
            is_shelter=None,
            building=None,
            params=params,
        )

    # Assert
    assert result.pagination.total == 3
    assert result.pagination.has_more is False
    assert result.items == []


# --- 6. SQL-компіляція фільтрів часу для PostgreSQL та SQLite ---
def test_time_filters_compile_for_postgres_and_sqlite():
    stmt = _apply_time_filters(_free_slots_query(), None, time(10, 0), time(15, 0))

    pg_sql = str(stmt.compile(dialect=postgresql.dialect()))
    sqlite_sql = str(stmt.compile(dialect=sqlite.dialect()))

    assert "timezone('Europe/Kyiv'" in pg_sql
    assert "NOT (EXISTS" in pg_sql
    assert "kyiv_hms(" in sqlite_sql
