"""FR-009 + REL-001: закриття слота з підтвердженням і одночасне скасування клієнтом.

Обидва запити блокують спершу слот, потім бронювання (однаковий порядок блокувань не дає
deadlock). Тест перевіряє інваріант для паралельних запитів: жодного 500, і хоч би хто встиг
першим, у кінці бронювання скасоване, а слот закритий (скасування клієнтом не «відкриває» слот
знову). Момент гонки не відтворюється детерміновано, тож тест — перевірка інваріанту, а не
доказ відсутності deadlock.

Потрібна PostgreSQL: SQLite ігнорує SELECT ... FOR UPDATE.
    TEST_DATABASE_URL=postgresql+psycopg://user@localhost:5432/reserveflow_test pytest
"""

import asyncio
import os
from datetime import datetime, timedelta, timezone
from uuid import UUID

import httpx
import pytest
from sqlmodel import Session

from conftest import auth
from main import app
from mocks import BOOKING_1_ID, SLOT_2_ID
from models import Booking, BookingStatus, TimeSlot

pytestmark = [
    pytest.mark.skipif(
        not os.getenv("TEST_DATABASE_URL", "").startswith("postgresql"),
        reason="потрібна тестова PostgreSQL (TEST_DATABASE_URL)",
    ),
    pytest.mark.req("FR-009", "REL-001"),
]

ROUNDS = 5


def _reset(db_engine) -> None:
    """Слот у майбутньому (клієнт ще може скасувати), відкритий, бронювання підтверджене."""
    start = datetime.now(timezone.utc) + timedelta(days=2)
    with Session(db_engine) as s:
        slot = s.get(TimeSlot, UUID(SLOT_2_ID))
        slot.start_time, slot.end_time = start, start + timedelta(minutes=80)
        slot.is_available, slot.closure_reason = True, None
        booking = s.get(Booking, UUID(BOOKING_1_ID))
        booking.status, booking.rejection_reason = BookingStatus.CONFIRMED, None
        s.add_all([slot, booking])
        s.commit()


async def _close_and_cancel_together() -> list[httpx.Response]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        return await asyncio.gather(
            http.patch(
                f"/api/v1/slots/{SLOT_2_ID}",
                headers=auth("provider"),
                json={
                    "is_available": False,
                    "closure_reason": "Ремонт",
                    "confirm_cancel_bookings": True,
                },
            ),
            http.patch(
                f"/api/v1/bookings/{BOOKING_1_ID}",
                headers=auth("client"),
                json={"status": "Cancelled"},
            ),
        )


def test_close_slot_and_client_cancel_in_parallel_stay_consistent(override_session, db_engine):
    for _ in range(ROUNDS):
        _reset(db_engine)
        close, cancel = asyncio.run(_close_and_cancel_together())

        assert close.status_code == 200, close.text
        # Клієнт або встиг першим (200), або бачить, що бронювання вже скасовано (409)
        assert cancel.status_code in (200, 409), cancel.text
        with Session(db_engine) as s:
            assert s.get(Booking, UUID(BOOKING_1_ID)).status == BookingStatus.CANCELLED
            assert s.get(TimeSlot, UUID(SLOT_2_ID)).is_available is False


# Використання ШІ: тест підготовано за допомогою Claude Code за зразком
# tests/test_booking_concurrency.py; сценарій і інваріанти перевірено учасниками команди.
