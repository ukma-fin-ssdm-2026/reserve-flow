"""Перенос даних з mocks.py в БД. Ідемпотентний: повторний запуск оновлює ті самі рядки.

cd src/api && python seed.py            # create_all + seed
cd src/api && python seed.py --reset    # спочатку drop_all
"""

import argparse
import os
import uuid
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache

from sqlmodel import Session, SQLModel

import mocks
from db import get_engine, init_db
from models import (
    Booking,
    BookingStatus,
    BuildingEN,
    BuildingUA,
    ModerationStatus,
    Role,
    Room,
    TimeSlot,
    User,
)
from security import hash_password

# mocks.py містить лише ID користувачів; решта — з тестів автентифікації (L4-05)
MOCK_USERS = [
    (mocks.USER_CLIENT_ID, "client@ukma.edu.ua", "Тестовий Клієнт", Role.CLIENT),
    (mocks.USER_PROVIDER_ID, "provider@ukma.edu.ua", "Тестовий Постачальник", Role.PROVIDER),
    (mocks.USER_ADMIN_ID, "admin@ukma.edu.ua", "Тестовий Адміністратор", Role.ADMIN),
]


# Хеш, якого не дає жоден пароль: без SEED_USER_PASSWORD увійти неможливо.
NO_LOGIN_HASH = "!no-login"


@lru_cache(maxsize=None)
def _password_hash_for(user_id: str, password: str) -> str:
    # bcrypt навмисно повільний (~0,25 с); кеш, щоб тести не хешували заново на кожен seed
    return hash_password(password)


def _seed_password_hash(user_id: str) -> str:
    """Пароль тестових користувачів — зі змінної SEED_USER_PASSWORD (.env), не з коду."""
    password = os.getenv("SEED_USER_PASSWORD")
    return _password_hash_for(user_id, password) if password else NO_LOGIN_HASH


def build_objects() -> list[SQLModel]:
    objs: list[SQLModel] = [
        User(
            id=uuid.UUID(uid),
            email=email,
            full_name=name,
            role=role,
            password_hash=_seed_password_hash(uid),
        )
        for uid, email, name, role in MOCK_USERS
    ]
    objs += [
        Room(
            id=uuid.UUID(r["id"]),
            provider_id=uuid.UUID(r["provider_id"]),
            name_ua=r["name_ua"],
            name_en=r["name_en"],
            building_ua=BuildingUA(r["building_ua"]),
            building_en=BuildingEN(r["building_en"]),
            room_number=r["room_number"],
            capacity=r["capacity"],
            has_projector=r["has_projector"],
            is_shelter=r["is_shelter"],
            moderation_status=ModerationStatus(r["moderation_status"]),
            approved_by=(
                uuid.UUID(mocks.USER_ADMIN_ID) if r["moderation_status"] == "Approved" else None
            ),
        )
        for r in mocks.ROOMS
    ]
    objs += [
        TimeSlot(
            id=uuid.UUID(s["id"]),
            room_id=uuid.UUID(s["room_id"]),
            start_time=s["start_time"].astimezone(timezone.utc),
            end_time=s["end_time"].astimezone(timezone.utc),
            is_available=s["is_available"],
            closure_reason=s["closure_reason"],
        )
        for s in mocks.SLOTS
    ]
    objs += [
        Booking(
            id=uuid.UUID(b["id"]),
            client_id=uuid.UUID(b["client_id"]),
            slot_id=uuid.UUID(b["slot_id"]),
            status=BookingStatus(b["status"]),
            purpose=b["purpose"],
            rejection_reason=b["rejection_reason"],
            created_at=b["created_at"],
        )
        for b in mocks.BOOKINGS
    ]
    return objs


# Демо-слоти для живої демонстрації (Render, фінальний захист): слоти в mocks.py мають фіксовані
# дати й з часом опиняються в минулому, тож бронювати було б нічого. Тут — пари НаУКМА в будні
# на DEMO_DAYS днів уперед від поточної дати в обох приміщеннях. ID детерміновані (uuid5 від
# приміщення і часу), тож повторний seed на кожному старті сервера не створює дублікатів.
DEMO_DAYS = 14
DEMO_PAIRS = [
    (time(8, 30), time(9, 50)),
    (time(10, 0), time(11, 20)),
    (time(11, 40), time(13, 0)),
    (time(13, 30), time(14, 50)),
    (time(15, 0), time(16, 20)),
]
_DEMO_NAMESPACE = uuid.UUID("d3000000-0000-4000-8000-000000000000")


def build_demo_slots(now: datetime, days: int = DEMO_DAYS) -> list[TimeSlot]:
    """Майбутні слоти в будні на `days` днів від `now` (час за Києвом) для обох приміщень."""
    today: date = now.astimezone(mocks.KYIV).date()
    slots: list[TimeSlot] = []
    for offset in range(days):
        day = today + timedelta(days=offset)
        if day.weekday() >= 5:  # субота, неділя
            continue
        for room_id in (mocks.ROOM_1_ID, mocks.ROOM_2_ID):
            for start, end in DEMO_PAIRS:
                start_at = datetime.combine(day, start, tzinfo=mocks.KYIV)
                if start_at <= now:
                    continue
                slots.append(
                    TimeSlot(
                        id=uuid.uuid5(_DEMO_NAMESPACE, f"{room_id}/{start_at.isoformat()}"),
                        room_id=uuid.UUID(room_id),
                        start_time=start_at.astimezone(timezone.utc),
                        end_time=datetime.combine(day, end, tzinfo=mocks.KYIV).astimezone(
                            timezone.utc
                        ),
                        is_available=True,
                        closure_reason=None,
                    )
                )
    return slots


def seed_demo_slots(session: Session, now: datetime) -> int:
    """Додає демо-слоти, яких ще немає. Наявні (зокрема заброньовані чи закриті) не змінює."""
    added = 0
    for slot in build_demo_slots(now):
        if session.get(TimeSlot, slot.id) is None:
            session.add(slot)
            added += 1
    session.commit()
    return added


def seed(session: Session) -> None:
    for obj in build_objects():  # порядок = порядок залежностей FK
        session.merge(obj)
    session.commit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop_all перед створенням")
    args = parser.parse_args()
    engine = get_engine()
    if args.reset:
        SQLModel.metadata.drop_all(engine)
    init_db(engine)
    with Session(engine) as session:
        seed(session)
        # Додатковий слот менш ніж за 2 год від поточного моменту для живої демонстрації
        # правила 409 CANCELLATION_TOO_LATE (FR-007) у Swagger UI на Render.
        soon_start = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(
            hours=1
        )
        session.merge(
            TimeSlot(
                id=uuid.UUID("b2000000-0000-4000-8000-000000000006"),
                room_id=uuid.UUID(mocks.ROOM_2_ID),
                start_time=soon_start,
                end_time=soon_start + timedelta(minutes=80),
                is_available=True,
                closure_reason=None,
            )
        )
        session.commit()
        added = seed_demo_slots(session, datetime.now(timezone.utc))
    print(f"Seed виконано. Нових демо-слотів: {added}.")
    if not os.getenv("SEED_USER_PASSWORD"):
        print("УВАГА: SEED_USER_PASSWORD не задано — тестові користувачі не зможуть увійти.")
