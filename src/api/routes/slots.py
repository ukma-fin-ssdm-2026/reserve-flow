"""Кінцеві точки для роботи з часовими слотами."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy import String
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import FunctionElement
from sqlmodel import Session, func, select

from config import API_PREFIX
from db import get_session
from deps import get_current_user, require_role
from errors import AppError, ErrorCode, ErrorDetail, error_responses
from mocks import KYIV
from models import (
    ActorType,
    AuditAction,
    AuditLog,
    Booking,
    BookingStatus,
    EntityType,
    ModerationStatus,
    Room,
    TimeSlot,
    User,
)
from schemas.auth import Role, UserOut
from schemas.common import Page, PaginationParams, page_of, pagination_params
from schemas.rooms import BuildingEnum
from schemas.slots import SlotOut, SlotPatchIn
from services.bookings import cancel_bookings_for_closed_slot, find_active_bookings_on_slot
from services.email import notify_user_by_email
from services.exceptions import SlotNotFound
from services.rooms import lock_slot, provider_not_blocked

# Усі кінцеві точки потребують токена (D-06, default deny): без нього -> 401.
router = APIRouter(
    prefix=f"{API_PREFIX}/slots",
    tags=["slots"],
    dependencies=[Depends(get_current_user)],
)


def _to_kyiv(dt: datetime) -> datetime:
    """Конвертує datetime з БД у часовий пояс Києва (враховує naive UTC з SQLite)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(KYIV)


def _slot_to_out(slot: TimeSlot) -> SlotOut:
    return SlotOut(
        id=slot.id,
        room_id=slot.room_id,
        start_time=_to_kyiv(slot.start_time),
        end_time=_to_kyiv(slot.end_time),
        is_available=slot.is_available,
        closure_reason=slot.closure_reason,
    )


def _validate_time_range(start, end) -> None:
    "Helper function to validate the slot patch time."
    if start and end and end <= start:
        raise AppError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Некоректні дані запиту",
            [
                ErrorDetail(
                    field="end", issue="Час закінчення має бути строго пізніше за час початку"
                )
            ],
        )


class _KyivHms(FunctionElement):
    """Час доби (HH:MM:SS) у часовому поясі Europe/Kyiv на боці СКБД."""

    type = String()
    inherit_cache = True


@compiles(_KyivHms, "postgresql")
def _compile_kyiv_hms_pg(element, compiler, **kw) -> str:
    (col,) = list(element.clauses)
    return f"to_char(timezone('Europe/Kyiv', {compiler.process(col, **kw)}), 'HH24:MI:SS')"


@compiles(_KyivHms, "sqlite")
def _compile_kyiv_hms_sqlite(element, compiler, **kw) -> str:
    (col,) = list(element.clauses)
    return f"kyiv_hms({compiler.process(col, **kw)})"


def _free_slots_query():
    """Базовий SQL-запит вільних слотів: не закриті й без активного бронювання (NOT EXISTS)."""
    active_booking = (
        select(Booking.id)
        .where(
            Booking.slot_id == TimeSlot.id,
            Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
        )
        .exists()
    )
    return (
        select(TimeSlot)
        .join(Room, TimeSlot.room_id == Room.id)
        .where(
            TimeSlot.is_available.is_(True),
            Room.moderation_status == ModerationStatus.APPROVED,
            provider_not_blocked(),
            ~active_booking,
        )
    )


def _apply_room_filters(
    stmt,
    room_id: UUID | None,
    capacity: int | None,
    has_projector: bool | None,
    is_shelter: bool | None,
    building: BuildingEnum | None,
):
    """Додає до SQL-запиту фільтри за приміщенням і його властивостями."""
    if room_id is not None:
        stmt = stmt.where(TimeSlot.room_id == room_id)
    if capacity is not None:
        stmt = stmt.where(Room.capacity >= capacity)
    if has_projector is not None:
        stmt = stmt.where(Room.has_projector == has_projector)
    if is_shelter is not None:
        stmt = stmt.where(Room.is_shelter == is_shelter)
    if building is not None:
        stmt = stmt.where(Room.building_ua == building.value)
    return stmt


def _apply_time_filters(
    stmt,
    search_date: date | None,
    start: time | None,
    end: time | None,
):
    """Додає до SQL-запиту фільтри за датою та інтервалом часу (за Києвом)."""
    if search_date is not None:
        day_start = datetime.combine(search_date, time.min, tzinfo=KYIV).astimezone(timezone.utc)
        day_end = datetime.combine(
            search_date + timedelta(days=1), time.min, tzinfo=KYIV
        ).astimezone(timezone.utc)
        stmt = stmt.where(TimeSlot.start_time >= day_start, TimeSlot.start_time < day_end)
    if start is not None:
        stmt = stmt.where(_KyivHms(TimeSlot.start_time) >= start.strftime("%H:%M:%S"))
    if end is not None:
        stmt = stmt.where(_KyivHms(TimeSlot.end_time) <= end.strftime("%H:%M:%S"))
    return stmt


@router.get(
    "",
    response_model=Page[SlotOut],
    summary="Пошук вільних слотів",
    description=(
        "Повертає вільні слоти (FR-003): слот не закритий постачальником і не має активного "
        "бронювання (`Pending` / `Confirmed`). "
        "Усі фільтри необов'язкові й поєднуються через «і»:\n\n"
        "* `room_id` — слоти конкретного приміщення "
        "(D-02: плоска структура замість `/rooms/{id}/slots`);\n"
        "* `date` — слот у цей день;\n"
        "* `start` / `end` — слот повністю в інтервалі: "
        "починається не раніше `start` і закінчується не пізніше `end`;\n"
        "* `capacity` — місткість приміщення не менша;\n"
        "* `has_projector`, `is_shelter`, `building` — властивості приміщення.\n\n"
        "Час — за Києвом. Якщо `end <= start`, повертається `422`."
    ),
    responses=error_responses(401, 422, 500),
)
def search_slots(
    session: Annotated[Session, Depends(get_session)],
    room_id: UUID | None = Query(None, description="ID приміщення"),
    search_date: date | None = Query(None, alias="date", description="Дата для пошуку"),
    start: time | None = Query(None, description="Початок інтервалу"),
    end: time | None = Query(None, description="Кінець інтервалу"),
    capacity: int | None = Query(None, ge=1, le=500, description="Мінімальна місткість"),
    has_projector: bool | None = Query(None, description="Проєктор"),
    is_shelter: bool | None = Query(None, description="Укриття"),
    building: BuildingEnum | None = Query(None, description="Корпус"),
    params: PaginationParams = Depends(pagination_params),
) -> Page[SlotOut]:
    """Фільтрує й пагінує вільні слоти на боці БД (Лаб 9, №5)."""
    _validate_time_range(start, end)
    stmt = _free_slots_query()
    stmt = _apply_room_filters(stmt, room_id, capacity, has_projector, is_shelter, building)
    stmt = _apply_time_filters(stmt, search_date, start, end)

    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = session.exec(
        stmt.order_by(TimeSlot.start_time, TimeSlot.id).offset(params.offset).limit(params.limit)
    ).all()
    return page_of([_slot_to_out(slot) for slot in rows], params, total)


@router.patch(
    "/{slot_id}",
    response_model=SlotOut,
    summary="Змінити статус слота",
    description=(
        "Дозволяє постачальнику закрити або відкрити слот (FR-008, FR-009). "
        "Під час закриття `closure_reason` обов'язковий, інакше `422`.\n\n"
        "**Слот з активним бронюванням (FR-009)** закривається у два кроки:\n"
        "1. Запит без підтвердження повертає `409 ACTIVE_BOOKING_NEEDS_CONFIRMATION`; "
        "у `details` — скільки бронювань буде скасовано.\n"
        "2. Повторний запит з `confirm_cancel_bookings: true` закриває слот і скасовує "
        "бронювання (`Cancelled`, причина — `closure_reason`). Клієнт отримує сповіщення "
        "у вебінтерфейсі й email, у журналі дій з'являються `BookingCancelled` і "
        "`SlotStatusChanged`."
    ),
    responses=error_responses(401, 403, 404, 409, 422, 500),
)
def patch_slot(
    payload: SlotPatchIn,
    session: Annotated[Session, Depends(get_session)],
    # Лише постачальник; інша роль -> 403 (D-06)
    current_user: Annotated[UserOut, Depends(require_role(Role.PROVIDER))],
    slot_id: str = Path(..., description="ID слота"),
) -> SlotOut:
    """Оновлення статусу слота в БД (тільки для постачальника)."""
    try:
        slot_uuid = UUID(slot_id)
    except ValueError:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Слот не знайдено")

    # 1. Пошук слота в БД (404) з блокуванням рядка: паралельне бронювання цього слота
    # чекає на завершення транзакції й бачить його вже закритим.
    try:
        slot = lock_slot(session, slot_uuid)
    except SlotNotFound:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Слот не знайдено")

    # 2. Перевірка приналежності кімнати поточному постачальнику (403)
    room = session.get(Room, slot.room_id)
    if not room or str(room.provider_id) != str(current_user.id):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            ErrorCode.FORBIDDEN,
            "Немає прав для редагування слотів чужої кімнати",
        )

    # 3. Активні бронювання (FR-009): без підтвердження -> 409, з підтвердженням -> скасування
    notifications = []
    if not payload.is_available:
        active_bookings = find_active_bookings_on_slot(session, slot.id)
        if active_bookings and not payload.confirm_cancel_bookings:
            raise AppError(
                status.HTTP_409_CONFLICT,
                ErrorCode.ACTIVE_BOOKING_NEEDS_CONFIRMATION,
                "Слот має активне бронювання. Щоб закрити слот і скасувати бронювання, "
                "повторіть запит з confirm_cancel_bookings: true.",
                [
                    ErrorDetail(
                        field="confirm_cancel_bookings",
                        issue=f"Буде скасовано активних бронювань: {len(active_bookings)}",
                    )
                ],
            )
        notifications = cancel_bookings_for_closed_slot(
            session, active_bookings, UUID(str(current_user.id)), payload.closure_reason.strip()
        )

    # 4. Збереження змін і запис аудиту (FR-008, FR-009, FR-013) в одній транзакції
    slot.is_available = payload.is_available
    slot.closure_reason = None if payload.is_available else payload.closure_reason
    session.add(slot)
    session.add(
        AuditLog(
            actor_type=ActorType.USER,
            user_id=UUID(str(current_user.id)),
            action=AuditAction.SLOT_STATUS_CHANGED,
            entity_type=EntityType.TIME_SLOT,
            entity_id=slot.id,
            details=slot.closure_reason,
        )
    )
    session.commit()
    session.refresh(slot)

    # Email клієнтам — після commit: збій пошти не скасовує закриття слота
    for notification in notifications:
        client_user = session.get(User, notification.user_id)
        if client_user is not None:
            notify_user_by_email(
                session,
                to_email=client_user.email,
                subject="Reserve Flow: бронювання скасовано",
                body=f"{notification.message_ua}\n\n{notification.message_en}",
                entity_id=notification.id,
            )

    return _slot_to_out(slot)

    # Використання ШІ: При написанні коду було використано допомогу ШІ Gemini та Claude.
    # Код вичитано, відредаговано та затверджено учасниками команди
