"""Доменні винятки сервісів. Роутер перетворює їх на AppError / HTTP-відповідь."""


class SlotNotFound(Exception):
    """Слота з таким id не існує (-> 404 NOT_FOUND)."""


class SlotUnavailable(Exception):
    """Слот закрито постачальником або він має активне бронювання (-> 409 SLOT_UNAVAILABLE)."""


class WeakPassword(Exception):
    """Пароль не відповідає правилам надійності (-> 422 VALIDATION_ERROR).

    problems — коди порушених правил із security.validate_password_strength.
    """

    def __init__(self, problems: list[str]) -> None:
        super().__init__(", ".join(problems))
        self.problems = problems


class InvalidCurrentPassword(Exception):
    """Під час зміни пароля введено невірний поточний пароль (-> 400 INVALID_CURRENT_PASSWORD)."""


class RoomNotFound(Exception):
    """Приміщення з таким id не існує (-> 404 NOT_FOUND)."""


class NotRoomOwner(Exception):
    """Приміщення належить іншому постачальнику (-> 403 FORBIDDEN)."""


class RoomAlreadyExists(Exception):
    """У цьому корпусі вже зареєстровано приміщення з таким номером (-> 409 ROOM_ALREADY_EXISTS)."""


class InvalidRoomModerationTransition(Exception):
    """Приміщення не перебуває у стані очікування модерації (-> 409 INVALID_STATUS_TRANSITION)."""


class UserNotFound(Exception):
    """Користувача з таким id не існує (-> 404 NOT_FOUND)."""


class CannotChangeAdminRole(Exception):
    """Спроба змінити власну роль або роль іншого адміністратора (-> 403 FORBIDDEN)."""


class ProviderHasRooms(Exception):
    """Постачальник ще відповідає за приміщення, тож його роль змінити не можна,
    доки адміністратор не призначить їх іншому постачальнику (-> 409 PROVIDER_HAS_ROOMS)."""

    def __init__(self, rooms_count: int) -> None:
        super().__init__(str(rooms_count))
        self.rooms_count = rooms_count


class CannotBlockAdmin(Exception):
    """Спроба заблокувати власний акаунт або іншого адміністратора (-> 403 FORBIDDEN)."""


class InvalidRoomProvider(Exception):
    """Новим відповідальним за приміщення можна призначити лише незаблокованого постачальника
    (-> 422 VALIDATION_ERROR)."""
