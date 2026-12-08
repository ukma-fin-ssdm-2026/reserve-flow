"""Кінцеві точки для роботи з приміщеннями та подання заявок постачальника (FR-003, FR-011)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlmodel import Session, func, select

from config import API_PREFIX
from db import get_session
from deps import CurrentUser, get_current_user, require_role
from errors import AppError, ErrorCode, error_responses
from models import ModerationStatus, Room
from schemas.auth import Role, UserOut
from schemas.common import Page, PaginationParams, page_of, pagination_params
from schemas.rooms import ModerationStatusEnum, RoomCreate, RoomOut, RoomUpdate
from services.exceptions import NotRoomOwner, RoomAlreadyExists, RoomNotFound
from services.rooms import (
    is_provider_blocked,
    load_rooms_context,
    provider_not_blocked,
    room_to_out,
    submit_room_request,
    update_room_request,
)

# Усі кінцеві точки потребують токена (D-06, default deny): без нього -> 401.
router = APIRouter(
    prefix=f"{API_PREFIX}/rooms",
    tags=["rooms"],
    dependencies=[Depends(get_current_user)],
)


def _visible_rooms_stmt(user: UserOut, status_filter: ModerationStatusEnum | None):
    stmt = select(Room)
    if user.role == Role.CLIENT:
        # Приміщення заблокованого постачальника заморожені й клієнту не показуються (FR-012).
        return stmt.where(
            Room.moderation_status == ModerationStatus.APPROVED, provider_not_blocked()
        )
    if user.role == Role.PROVIDER:
        stmt = stmt.where(Room.provider_id == UUID(str(user.id)))
    if status_filter is not None:
        stmt = stmt.where(Room.moderation_status == ModerationStatus(status_filter.value))
    return stmt


@router.get(
    "",
    response_model=Page[RoomOut],
    summary="Список приміщень",
    description=(
        "Повертає сторінку приміщень відповідно до ролі (FR-002, FR-011):\n\n"
        "* `Provider` — власні приміщення в усіх станах модерації (`Pending`, `Approved`, "
        "`Rejected`);\n"
        "* `Admin` — усі приміщення системи;\n"
        "* `Client` — лише погоджені приміщення (`Approved`) незаблокованих постачальників."
    ),
    responses=error_responses(401, 422, 503),
)
def list_rooms(
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    params: Annotated[PaginationParams, Depends(pagination_params)],
    status_filter: Annotated[
        ModerationStatusEnum | None,
        Query(alias="status", description="Фільтр за статусом модерації"),
    ] = None,
) -> Page[RoomOut]:
    stmt = _visible_rooms_stmt(current_user, status_filter)
    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = list(
        session.exec(
            stmt.order_by(Room.building_ua, Room.room_number, Room.id)
            .offset(params.offset)
            .limit(params.limit)
        ).all()
    )
    emails, reasons, blocked = load_rooms_context(session, rows)
    return page_of([room_to_out(r, emails, reasons, blocked) for r in rows], params, total)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=RoomOut,
    summary="Подати запит на додавання приміщення",
    description=(
        "Створює нове приміщення постачальника зі статусом `Pending` і відправляє його "
        "на модерацію адміністратору (FR-011, US-001). До погодження адміністратором "
        "приміщення не публікується в пошуку слотів."
    ),
    responses=error_responses(401, 403, 409, 422, 503),
)
def create_room_request(
    payload: RoomCreate,
    response: Response,
    current_user: Annotated[UserOut, Depends(require_role(Role.PROVIDER))],
    session: Annotated[Session, Depends(get_session)],
) -> RoomOut:
    try:
        room = submit_room_request(session, UUID(str(current_user.id)), payload)
    except RoomAlreadyExists:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.ROOM_ALREADY_EXISTS,
            "У цьому корпусі вже існує приміщення з таким номером",
        ) from None

    response.headers["Location"] = f"{API_PREFIX}/rooms/{room.id}"
    emails, reasons, blocked = load_rooms_context(session, [room])
    return room_to_out(room, emails, reasons, blocked)


@router.patch(
    "/{room_id}",
    response_model=RoomOut,
    summary="Подати запит на редагування приміщення",
    description=(
        "Оновлює дані власного приміщення постачальника і переводить його в статус "
        "`Pending` для повторної модерації адміністратором до публікації змін (FR-011)."
    ),
    responses=error_responses(401, 403, 404, 409, 422, 503),
)
def edit_room_request(
    room_id: Annotated[UUID, Path(description="ID приміщення")],
    payload: RoomUpdate,
    current_user: Annotated[UserOut, Depends(require_role(Role.PROVIDER))],
    session: Annotated[Session, Depends(get_session)],
) -> RoomOut:
    try:
        room = update_room_request(session, room_id, UUID(str(current_user.id)), payload)
    except RoomNotFound:
        raise AppError(
            status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Кімнату не знайдено"
        ) from None
    except NotRoomOwner:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            ErrorCode.FORBIDDEN,
            "Немає прав для редагування чужого приміщення",
        ) from None
    except RoomAlreadyExists:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.ROOM_ALREADY_EXISTS,
            "У цьому корпусі вже існує приміщення з таким номером",
        ) from None

    emails, reasons, blocked = load_rooms_context(session, [room])
    return room_to_out(room, emails, reasons, blocked)


@router.get(
    "/{room_id}",
    response_model=RoomOut,
    summary="Деталі кімнати",
    description="Повертає детальну інформацію про кімнату за її ідентифікатором.",
    responses=error_responses(401, 404, 422, 500),
)
def get_room(
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    room_id: str = Path(..., description="ID кімнати"),
) -> RoomOut:
    """Отримання деталей кімнати з БД."""
    try:
        room_uuid = UUID(room_id)
    except ValueError:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Кімнату не знайдено")

    room = session.get(Room, room_uuid)
    if not room:
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Кімнату не знайдено")
    if current_user.role == Role.CLIENT and (
        room.moderation_status != ModerationStatus.APPROVED or is_provider_blocked(session, room)
    ):
        raise AppError(status.HTTP_404_NOT_FOUND, ErrorCode.NOT_FOUND, "Кімнату не знайдено")

    emails, reasons, blocked = load_rooms_context(session, [room])
    return room_to_out(room, emails, reasons, blocked)


# Використання ШІ: При написанні коду було використано допомогу ШІ Gemini та Claude.
# Код вичитано, відредаговано та затверджено учасниками команди.
