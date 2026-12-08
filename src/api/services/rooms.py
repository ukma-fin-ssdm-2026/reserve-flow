"""Room Management Service: блокування слотів і життєвий цикл модерації кімнат (FR-011)."""

import re
import uuid
from datetime import datetime, time, timedelta, timezone
from uuid import UUID

from sqlmodel import Session, func, select, update

from mocks import KYIV
from models import (
    ActorType,
    AuditAction,
    AuditLog,
    BuildingEN,
    BuildingUA,
    EntityType,
    ModerationStatus,
    Room,
    TimeSlot,
    User,
)
from schemas.rooms import RoomCreate, RoomOut, RoomUpdate
from services.exceptions import (
    InvalidRoomModerationTransition,
    NotRoomOwner,
    RoomAlreadyExists,
    RoomNotFound,
    SlotNotFound,
)

# Стандартні пари НаУКМА в будні на 14 днів уперед для нової погодженої аудиторії (US-001).
_MODERATION_SLOT_DAYS = 14
_NAUKMA_PAIRS = (
    (time(8, 30), time(9, 50)),
    (time(10, 0), time(11, 20)),
    (time(11, 40), time(13, 0)),
    (time(13, 30), time(14, 50)),
    (time(15, 0), time(16, 20)),
)
_ROOM_SLOT_NAMESPACE = uuid.UUID("d3000000-0000-4000-8000-000000000000")
_AUDITORIUM_PREFIX = re.compile(r"^Аудиторія\s+", re.IGNORECASE)


def lock_slot(session: Session, slot_id: UUID) -> TimeSlot:
    """SELECT ... FOR UPDATE по слоту. Блокування тримається до COMMIT/ROLLBACK
    поточної транзакції (REL-001). У SQLite FOR UPDATE ігнорується."""
    statement = (
        select(TimeSlot)
        .where(TimeSlot.id == slot_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    slot = session.exec(statement).one_or_none()
    if slot is None:
        raise SlotNotFound(str(slot_id))
    return slot


def building_en_for(building_ua: BuildingUA) -> BuildingEN:
    """Повертає відповідну англійську назву корпусу за ключем переліку."""
    return BuildingEN[building_ua.name]


def default_name_en(name_ua: str) -> str:
    """Формує англійську назву за замовчуванням, якщо постачальник її не вказав."""
    return _AUDITORIUM_PREFIX.sub("Room ", name_ua)


def _ensure_unique_room(
    session: Session,
    building_ua: BuildingUA,
    room_number: str,
    exclude_id: UUID | None = None,
) -> None:
    stmt = select(Room.id).where(
        Room.building_ua == building_ua,
        func.lower(Room.room_number) == room_number.lower(),
    )
    if exclude_id is not None:
        stmt = stmt.where(Room.id != exclude_id)
    if session.exec(stmt).first() is not None:
        raise RoomAlreadyExists(f"{building_ua.value}, {room_number}")


def _ensure_future_slots(session: Session, room_id: UUID) -> None:
    """Генерує розклад вільних слотів у будні для щойно погодженої кімнати, якщо їх ще немає."""
    now = datetime.now(timezone.utc)
    existing = session.exec(
        select(TimeSlot.id).where(TimeSlot.room_id == room_id, TimeSlot.start_time > now).limit(1)
    ).first()
    if existing is not None:
        return

    today = now.astimezone(KYIV).date()
    for day_offset in range(_MODERATION_SLOT_DAYS):
        day = today + timedelta(days=day_offset)
        if day.weekday() >= 5:
            continue
        for pair_start, pair_end in _NAUKMA_PAIRS:
            start_kyiv = datetime.combine(day, pair_start, tzinfo=KYIV)
            if start_kyiv <= now:
                continue
            end_kyiv = datetime.combine(day, pair_end, tzinfo=KYIV)
            slot_id = uuid.uuid5(_ROOM_SLOT_NAMESPACE, f"{room_id}/{start_kyiv.isoformat()}")
            if session.get(TimeSlot, slot_id) is None:
                session.add(
                    TimeSlot(
                        id=slot_id,
                        room_id=room_id,
                        start_time=start_kyiv.astimezone(timezone.utc),
                        end_time=end_kyiv.astimezone(timezone.utc),
                        is_available=True,
                    )
                )


def submit_room_request(session: Session, provider_id: UUID, data: RoomCreate) -> Room:
    """Створює запит на нове приміщення зі статусом `Pending` і записує AuditLog (FR-011)."""
    b_ua = BuildingUA(data.building_ua.value)
    _ensure_unique_room(session, b_ua, data.room_number)

    room = Room(
        provider_id=provider_id,
        name_ua=data.name_ua,
        name_en=data.name_en or default_name_en(data.name_ua),
        building_ua=b_ua,
        building_en=building_en_for(b_ua),
        room_number=data.room_number,
        capacity=data.capacity,
        has_projector=data.has_projector,
        is_shelter=data.is_shelter,
        moderation_status=ModerationStatus.PENDING,
        approved_by=None,
    )
    try:
        session.add(room)
        session.flush()
        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=provider_id,
                action=AuditAction.ROOM_REQUEST_SUBMITTED,
                entity_type=EntityType.ROOM,
                entity_id=room.id,
                details=f"{b_ua.value}, ауд. {room.room_number}",
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(room)
    return room


def _apply_room_updates(room: Room, data: RoomUpdate) -> None:
    if data.name_ua is not None:
        room.name_ua = data.name_ua
        if data.name_en is None:
            room.name_en = default_name_en(data.name_ua)
    if data.name_en is not None:
        room.name_en = data.name_en
    if data.building_ua is not None:
        b_ua = BuildingUA(data.building_ua.value)
        room.building_ua = b_ua
        room.building_en = building_en_for(b_ua)
    if data.room_number is not None:
        room.room_number = data.room_number
    if data.capacity is not None:
        room.capacity = data.capacity
    if data.has_projector is not None:
        room.has_projector = data.has_projector
    if data.is_shelter is not None:
        room.is_shelter = data.is_shelter


def update_room_request(
    session: Session,
    room_id: UUID,
    provider_id: UUID,
    data: RoomUpdate,
) -> Room:
    """Оновлює параметри приміщення постачальника й повертає його на модерацію (`Pending`)."""
    room = session.get(Room, room_id)
    if room is None:
        raise RoomNotFound(str(room_id))
    if room.provider_id != provider_id:
        raise NotRoomOwner(str(room_id))

    target_building = (
        BuildingUA(data.building_ua.value) if data.building_ua is not None else room.building_ua
    )
    target_number = data.room_number if data.room_number is not None else room.room_number
    _ensure_unique_room(session, target_building, target_number, exclude_id=room.id)

    try:
        _apply_room_updates(room, data)
        room.moderation_status = ModerationStatus.PENDING
        room.approved_by = None
        session.add(room)
        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=provider_id,
                action=AuditAction.ROOM_REQUEST_SUBMITTED,
                entity_type=EntityType.ROOM,
                entity_id=room.id,
                details=f"{room.building_ua.value}, ауд. {room.room_number} (редагування)",
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(room)
    return room


def moderate_room(
    session: Session,
    room_id: UUID,
    admin_id: UUID,
    decision: ModerationStatus,
    reason: str | None = None,
) -> Room:
    """Погоджує або відхиляє запит на публікацію приміщення (FR-011, US-001)."""
    room = session.get(Room, room_id)
    if room is None:
        raise RoomNotFound(str(room_id))
    if room.moderation_status != ModerationStatus.PENDING:
        raise InvalidRoomModerationTransition(room.moderation_status.value)

    approved_by = admin_id if decision == ModerationStatus.APPROVED else None
    audit_action = (
        AuditAction.ROOM_APPROVED
        if decision == ModerationStatus.APPROVED
        else AuditAction.ROOM_REJECTED
    )

    try:
        changed = session.exec(
            update(Room)
            .where(Room.id == room_id, Room.moderation_status == ModerationStatus.PENDING)
            .values(moderation_status=decision, approved_by=approved_by)
        ).rowcount
        if changed != 1:
            raise InvalidRoomModerationTransition("Concurrent moderation change")

        if decision == ModerationStatus.APPROVED:
            _ensure_future_slots(session, room_id)

        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=admin_id,
                action=audit_action,
                entity_type=EntityType.ROOM,
                entity_id=room_id,
                details=reason,
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise

    session.refresh(room)
    return room


def load_rooms_context(
    session: Session,
    rooms: list[Room],
) -> tuple[dict[UUID, str], dict[UUID, str]]:
    """Пакетно підвантажує email постачальників і причину останнього рішення модерації."""
    if not rooms:
        return {}, {}

    provider_ids = {r.provider_id for r in rooms}
    emails = dict(session.exec(select(User.id, User.email).where(User.id.in_(provider_ids))).all())

    room_ids = {r.id for r in rooms}
    logs = session.exec(
        select(AuditLog)
        .where(
            AuditLog.entity_type == EntityType.ROOM,
            AuditLog.entity_id.in_(room_ids),
            AuditLog.action.in_([AuditAction.ROOM_APPROVED, AuditAction.ROOM_REJECTED]),
        )
        .order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
    ).all()
    reasons: dict[UUID, str] = {}
    for entry in logs:
        if entry.entity_id not in reasons and entry.details:
            reasons[entry.entity_id] = entry.details
    return emails, reasons


def room_to_out(
    room: Room,
    emails: dict[UUID, str] | None = None,
    reasons: dict[UUID, str] | None = None,
) -> RoomOut:
    reason = None
    if reasons and room.moderation_status == ModerationStatus.REJECTED:
        reason = reasons.get(room.id)
    return RoomOut(
        id=room.id,
        provider_id=room.provider_id,
        provider_email=emails.get(room.provider_id) if emails else None,
        name_ua=room.name_ua,
        name_en=room.name_en,
        capacity=room.capacity,
        has_projector=room.has_projector,
        is_shelter=room.is_shelter,
        building_ua=room.building_ua.value,
        building_en=room.building_en.value,
        room_number=room.room_number,
        moderation_status=room.moderation_status.value,
        approved_by=room.approved_by,
        decision_reason=reason,
    )


# Використання ШІ: сервіс розширено для FR-011 за допомогою ШІ; перевірено учасником команди.
