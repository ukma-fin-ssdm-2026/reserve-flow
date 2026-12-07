"""Перевірка двомовних даних приміщень (UA / EN) для підтримки FR-004 у вебінтерфейсі."""

import pytest

from mocks import ROOM_1_ID, ROOM_2_ID, ROOMS, find_by_id
from schemas.rooms import BuildingEnum, BuildingEnumEn, RoomOut

pytestmark = pytest.mark.req("FR-004")


def test_building_enums_have_1_to_1_ua_en_mapping():
    """Кожен український корпус у BuildingEnum має відповідник у BuildingEnumEn."""
    assert [m.name for m in BuildingEnum] == [m.name for m in BuildingEnumEn]


@pytest.mark.parametrize("room_id", [ROOM_1_ID, ROOM_2_ID], ids=["room-1-225", "room-3-101"])
def test_seed_rooms_provide_both_ua_and_en_labels(room_id):
    """Тестові кімнати містять коректні українські та англійські назви для перемикання UA ↔ EN."""
    raw = find_by_id(ROOMS, room_id)
    room = RoomOut.model_validate(raw)

    assert room.name_ua
    assert room.name_en
    assert room.name_ua != room.name_en
    assert room.building_ua.value != room.building_en.value


# Використання ШІ: для генерації тесту використано ШІ Gemini. Код перевірено учасником команди.
