"""BookingOut.slot: час слота і приміщення в списку та картці бронювання (для веб-інтерфейсу)."""

from datetime import datetime

import pytest

from conftest import auth
from mocks import BOOKINGS, KYIV, SLOT_1_ID

pytestmark = pytest.mark.req("FR-005", "FR-010")

BOOKING = BOOKINGS[0]


def test_list_includes_slot_time_and_room(client):
    response = client.get("/api/v1/bookings", headers=auth("provider"))

    assert response.status_code == 200
    item = next(b for b in response.json()["items"] if b["id"] == BOOKING["id"])
    slot = item["slot"]
    assert slot["room_name"]
    assert slot["building"].startswith("Корпус")
    assert slot["room_number"]
    assert datetime.fromisoformat(slot["start_time"]) < datetime.fromisoformat(slot["end_time"])


def test_single_booking_includes_slot_info(client):
    response = client.get(f"/api/v1/bookings/{BOOKING['id']}", headers=auth("admin"))

    assert response.status_code == 200
    assert response.json()["slot"]["room_id"]


def test_created_booking_includes_slot_start_in_kyiv_time(client):
    response = client.post(
        "/api/v1/bookings",
        headers=auth("client"),
        json={"slot_id": SLOT_1_ID, "purpose": "Зустріч команди"},
    )

    assert response.status_code == 201
    start = datetime.fromisoformat(response.json()["slot"]["start_time"])
    assert (start.astimezone(KYIV).hour, start.astimezone(KYIV).minute) == (14, 0)
