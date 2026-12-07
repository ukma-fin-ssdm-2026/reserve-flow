"""Лаб 9, №5 (друга половина, §4): GET /slots — фільтрація й пагінація на боці БД.

Перевіряє:
1. Збереження поведінки: виключення закритих слотів і слотів з активним бронюванням
   (Pending / Confirmed) через NOT EXISTS, доступність слотів після Cancelled / Rejected
   без дублювання рядків, фільтри за датою й часом у часовому поясі Києва (зимовий / літній
   час і межа доби), сталий порядок (start_time, id) та зшивання сторінок.
2. Усунення проблеми №5: сторінку вибирає СКБД (NOT EXISTS + LIMIT), а кількість SQL-запитів
   на сторінку стала й не залежить від кількості слотів і бронювань у БД.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event
from sqlmodel import Session

from conftest import auth
from mocks import KYIV, ROOM_1_ID, ROOM_2_ID, USER_CLIENT_ID
from models import Booking, BookingStatus, TimeSlot

pytestmark = pytest.mark.req("FR-003")

URL = "/api/v1/slots"
CLIENT = auth("client")
ROOM_1 = uuid.UUID(ROOM_1_ID)
ROOM_2 = uuid.UUID(ROOM_2_ID)
CLIENT_ID = uuid.UUID(USER_CLIENT_ID)


def _add_slots_and_bookings(session: Session, start_index: int, count: int) -> None:
    """Додає `count` слотів у дві кімнати з різними станами доступності й бронювань."""
    base = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    statuses = [
        None,
        BookingStatus.PENDING,
        BookingStatus.CONFIRMED,
        BookingStatus.CANCELLED,
        BookingStatus.REJECTED,
    ]
    for idx in range(start_index, start_index + count):
        slot = TimeSlot(
            room_id=ROOM_1 if idx % 2 == 0 else ROOM_2,
            start_time=base + timedelta(hours=2 * idx),
            end_time=base + timedelta(hours=2 * idx + 1),
            is_available=(idx % 7 != 6),
            closure_reason="Ремонт" if idx % 7 == 6 else None,
        )
        session.add(slot)
        session.flush()

        booking_status = statuses[idx % len(statuses)]
        if booking_status is not None and slot.is_available:
            rejected = booking_status == BookingStatus.REJECTED
            session.add(
                Booking(
                    client_id=CLIENT_ID,
                    slot_id=slot.id,
                    status=booking_status,
                    purpose=f"Тест #{idx}",
                    rejection_reason="Відмова" if rejected else None,
                )
            )
    session.commit()


@pytest.fixture
def populated_slots(db_engine):
    """БД із seed + 15 додаткових слотів із різними статусами бронювань."""
    with Session(db_engine) as session:
        _add_slots_and_bookings(session, 0, 15)
    return db_engine


def _expected_free_ids(engine) -> list[str]:
    """Еталонний список ID вільних слотів у порядку (start_time, id)."""
    with Session(engine) as session:
        active_slot_ids = {
            b.slot_id
            for b in session.query(Booking).all()
            if b.status in (BookingStatus.PENDING, BookingStatus.CONFIRMED)
        }
        slots = [
            s
            for s in session.query(TimeSlot).all()
            if s.is_available and s.id not in active_slot_ids
        ]
        slots.sort(key=lambda s: (s.start_time, s.id))
        return [str(s.id) for s in slots]


def _ids(response) -> list[str]:
    assert response.status_code == 200
    return [item["id"] for item in response.json()["items"]]


# --- Поведінка, яку треба зберегти -------------------------------------------------------


def test_not_exists_excludes_active_and_keeps_historical_without_duplicates(client, db_engine):
    """Слот з кількома Cancelled/Rejected бронюваннями повертається рівно один раз;
    слот з Pending або Confirmed — не повертається."""
    with Session(db_engine) as session:
        free_with_history = TimeSlot(
            room_id=ROOM_1,
            start_time=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 20, 11, 20, tzinfo=timezone.utc),
            is_available=True,
        )
        taken_confirmed = TimeSlot(
            room_id=ROOM_1,
            start_time=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 20, 13, 20, tzinfo=timezone.utc),
            is_available=True,
        )
        session.add_all([free_with_history, taken_confirmed])
        session.flush()

        # Дві історичні заявки на той самий слот не мають дублювати його у вибірці чи total
        session.add_all(
            [
                Booking(
                    client_id=CLIENT_ID,
                    slot_id=free_with_history.id,
                    status=BookingStatus.CANCELLED,
                    purpose="Скасована 1",
                ),
                Booking(
                    client_id=CLIENT_ID,
                    slot_id=free_with_history.id,
                    status=BookingStatus.REJECTED,
                    purpose="Відхилена 2",
                    rejection_reason="Зайнято",
                ),
                Booking(
                    client_id=CLIENT_ID,
                    slot_id=taken_confirmed.id,
                    status=BookingStatus.CONFIRMED,
                    purpose="Підтверджена",
                ),
            ]
        )
        session.commit()
        free_id = str(free_with_history.id)
        taken_id = str(taken_confirmed.id)

    response = client.get(URL, headers=CLIENT, params={"date": "2026-12-20"})
    body = response.json()

    assert _ids(response) == [free_id]
    assert taken_id not in _ids(response)
    assert body["pagination"]["total"] == 1


def test_kyiv_day_boundary_and_dst_time_filters(client, db_engine):
    """Межа доби та фільтри start/end працюють за київським часом (UTC+2 взимку, UTC+3 влітку)."""
    with Session(db_engine) as session:
        # 00:30 за Києвом 10.12 = 22:30 UTC 09.12 (у UTC ще попередній день!)
        early_kyiv = TimeSlot(
            room_id=ROOM_1,
            start_time=datetime(2026, 12, 10, 0, 30, tzinfo=KYIV).astimezone(timezone.utc),
            end_time=datetime(2026, 12, 10, 1, 30, tzinfo=KYIV).astimezone(timezone.utc),
            is_available=True,
        )
        # Літній слот 14:00–15:20 за Києвом (11:00–12:20 UTC, UTC+3)
        summer_slot = TimeSlot(
            room_id=ROOM_1,
            start_time=datetime(2026, 7, 15, 14, 0, tzinfo=KYIV).astimezone(timezone.utc),
            end_time=datetime(2026, 7, 15, 15, 20, tzinfo=KYIV).astimezone(timezone.utc),
            is_available=True,
        )
        session.add_all([early_kyiv, summer_slot])
        session.commit()
        early_id = str(early_kyiv.id)
        summer_id = str(summer_slot.id)

    # Слот о 00:30 за Києвом належить 2026-12-10, а не 2026-12-09
    assert _ids(client.get(URL, headers=CLIENT, params={"date": "2026-12-10"})) == [early_id]
    assert _ids(client.get(URL, headers=CLIENT, params={"date": "2026-12-09"})) == []

    # Пошук без date за вікном 14:00–15:30 знаходить і зимовий FREE_1, і літній summer_slot
    window_ids = _ids(
        client.get(URL, headers=CLIENT, params={"start": "14:00:00", "end": "15:30:00"})
    )
    assert summer_id in window_ids
    assert "b2000000-0000-4000-8000-000000000001" in window_ids
    assert early_id not in window_ids


def test_order_and_pages_join_into_full_list(client, populated_slots):
    expected = _expected_free_ids(populated_slots)
    pages: list[str] = []

    for offset in range(0, len(expected), 4):
        response = client.get(URL, headers=CLIENT, params={"limit": 4, "offset": offset})
        info = response.json()["pagination"]
        assert info["total"] == len(expected)
        assert info["has_more"] == (offset + 4 < len(expected))
        pages += _ids(response)

    assert pages == expected


@pytest.mark.parametrize("extra_offset", [-1, 0, 30])
def test_offset_boundaries(client, populated_slots, extra_offset):
    total = len(_expected_free_ids(populated_slots))
    offset = total + extra_offset
    expected_count = 1 if extra_offset == -1 else 0

    response = client.get(URL, headers=CLIENT, params={"limit": 5, "offset": offset})

    assert len(_ids(response)) == expected_count
    assert response.json()["pagination"] == {
        "limit": 5,
        "offset": offset,
        "total": total,
        "has_more": False,
    }


# --- Проблема №5 (§4): фільтр і пагінація виконуються в SQL ------------------------------


def _statements(client, engine) -> list[str]:
    """SQL-запити, виконані під час `GET /slots?limit=5`."""
    statements: list[str] = []

    def _on_execute(_conn, _cursor, statement, *_args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _on_execute)
    try:
        assert client.get(URL, headers=CLIENT, params={"limit": 5}).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", _on_execute)
    return statements


def test_page_and_not_exists_are_executed_by_database(client, populated_slots):
    """Вибірка слотів використовує EXISTS і LIMIT у SQL, а не завантажує таблиці в пам'ять."""
    stmts = _statements(client, populated_slots)
    page_selects = [s for s in stmts if "FROM time_slots" in s and "count(" not in s.lower()]

    assert len(page_selects) == 1, stmts
    sql = page_selects[0].upper()
    assert "EXISTS" in sql, page_selects[0]
    assert "LIMIT" in sql, page_selects[0]
    assert "ORDER BY" in sql, page_selects[0]


def _slot_statements(statements: list[str]) -> list[str]:
    """Лише запити пошуку слотів (без перевірки користувача з JWT у deps.py)."""
    return [s for s in statements if "FROM time_slots" in s]


def test_query_count_does_not_grow_with_slots_and_bookings(client, populated_slots):
    before = _statements(client, populated_slots)

    with Session(populated_slots) as session:
        _add_slots_and_bookings(session, 15, 40)
    after = _statements(client, populated_slots)

    assert len(before) == len(after), f"{len(before)} SQL-запитів до, {len(after)} — після"
    # Пошук слотів — рівно 2 запити: COUNT і сторінка з LIMIT
    assert len(_slot_statements(before)) == len(_slot_statements(after)) == 2


# Використання ШІ: тести підготовлено за допомогою ШІ Gemini та Claude на зразок
#  test_bookings_list_query.py;
# перевірено та затверджено учасником команди.
