"""Демо-слоти в seed: майбутні пари в будні, без дублікатів при повторному seed."""

from datetime import datetime, timezone

import pytest
from sqlmodel import Session, func, select

import mocks
from models import TimeSlot
from seed import DEMO_PAIRS, build_demo_slots, seed_demo_slots

pytestmark = pytest.mark.no_req("інфраструктура: демо-дані для розгортання на Render")

# Середа, 02.12.2026, 12:00 за Києвом (10:00 UTC): частина пар цього дня вже почалась
NOW = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)


def test_only_future_weekday_slots_for_both_rooms():
    slots = build_demo_slots(NOW, days=7)

    assert slots, "мають бути демо-слоти"
    assert all(slot.start_time > NOW for slot in slots)
    assert all(slot.start_time.astimezone(mocks.KYIV).weekday() < 5 for slot in slots)
    assert {str(slot.room_id) for slot in slots} == {mocks.ROOM_1_ID, mocks.ROOM_2_ID}
    # 02.12 лишились 2 пари з 5 (13:30, 15:00), далі 4 будні по 5 пар: (2 + 4 × 5) × 2 приміщення
    assert len(slots) == (2 + 4 * len(DEMO_PAIRS)) * 2


def test_slot_times_match_ukma_pairs_in_kyiv_time():
    slot = build_demo_slots(NOW, days=1)[0]

    start = slot.start_time.astimezone(mocks.KYIV)
    end = slot.end_time.astimezone(mocks.KYIV)
    assert (start.time(), end.time()) in DEMO_PAIRS


def test_ids_are_deterministic():
    first = {slot.id for slot in build_demo_slots(NOW)}
    second = {slot.id for slot in build_demo_slots(NOW)}

    assert first == second


def test_repeated_seed_adds_no_duplicates_and_keeps_closed_slots(db_engine):
    with Session(db_engine) as session:
        added = seed_demo_slots(session, NOW)
        assert added > 0
        before = session.exec(select(func.count()).select_from(TimeSlot)).one()

        # постачальник закрив один демо-слот — повторний seed не має його «відкрити»
        closed = session.get(TimeSlot, build_demo_slots(NOW)[0].id)
        closed.is_available = False
        closed.closure_reason = "Ремонт"
        session.add(closed)
        session.commit()

        assert seed_demo_slots(session, NOW) == 0
        assert session.exec(select(func.count()).select_from(TimeSlot)).one() == before
        session.refresh(closed)
        assert closed.is_available is False
