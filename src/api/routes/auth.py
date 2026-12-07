"""Автентифікація: реєстрація і видача JWT за email і паролем (ADR-003, L5-12, FR-001).

Єдині кінцеві точки, доступні без токена (default deny, Лекція 5).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, func, select

from config import API_PREFIX
from db import get_session
from deps import CurrentUser, to_user_out
from errors import AppError, ErrorCode, ErrorDetail, error_responses
from models import Role as UserRole
from models import User
from schemas.auth import RegisterRequest, TokenOut, TokenRequest, UserOut
from security import (
    access_token_ttl,
    create_access_token,
    verify_dummy_password,
    verify_password,
)
from services.exceptions import EmailAlreadyUsed, WeakPassword
from services.users import register_user

router = APIRouter(prefix=f"{API_PREFIX}/auth", tags=["auth"])

_INVALID_CREDENTIALS = "Невірний email або пароль"

# Пояснення до кодів security.validate_password_strength для details помилки 422
_PASSWORD_ISSUES = {
    "too_short": "Пароль має містити щонайменше 8 символів",
    "no_digit": "Пароль має містити хоча б одну цифру",
    "no_letter": "Пароль має містити хоча б одну літеру",
    "too_long": "Пароль задовгий: не більше 72 байтів у UTF-8",
}


def _token_for(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(str(user.id), user.role.value),
        expires_in=int(access_token_ttl().total_seconds()),
        user=to_user_out(user),
    )


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    summary="Зареєструватися",
    description=(
        "Створює обліковий запис клієнта (`Client`, за замовчуванням) або постачальника "
        "(`Provider`) і одразу повертає JWT — окремо входити не потрібно. "
        "Зареєструватися адміністратором не можна.\n\n"
        "Пароль: щонайменше 8 символів, хоча б одна літера й одна цифра, "
        "не більше 72 байтів у UTF-8. Зберігається лише bcrypt-хеш.\n\n"
        "Email уже зайнятий (без урахування регістру) → `409 EMAIL_ALREADY_USED`; "
        "слабкий пароль, некоректний email, ім'я чи роль → `422 VALIDATION_ERROR`."
    ),
    responses=error_responses(409, 422),
)
def register(
    data: RegisterRequest,
    session: Annotated[Session, Depends(get_session)],
) -> TokenOut:
    try:
        user = register_user(
            session,
            email=data.email,
            full_name=data.full_name,
            password=data.password,
            role=UserRole(data.role.value),
        )
    except WeakPassword as exc:
        raise AppError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Пароль недостатньо надійний",
            details=[
                ErrorDetail(field="password", issue=_PASSWORD_ISSUES.get(code, code))
                for code in exc.problems
            ],
        ) from None
    except EmailAlreadyUsed:
        raise AppError(
            status.HTTP_409_CONFLICT,
            ErrorCode.EMAIL_ALREADY_USED,
            "Користувач із таким email уже зареєстрований",
        ) from None
    return _token_for(user)


@router.post(
    "/token",
    response_model=TokenOut,
    summary="Отримати токен доступу",
    description=(
        "Перевіряє email і пароль (bcrypt-хеш у БД) і повертає JWT, який далі "
        "передається в заголовку `Authorization: Bearer <токен>` "
        "(кнопка **Authorize** у Swagger UI).\n\n"
        "Токен підписано секретом сервера (HS256), у ньому — id і роль користувача; "
        "строк дії — `expires_in` секунд.\n\n"
        "Тестові користувачі після `python src/api/seed.py`: `client@ukma.edu.ua`, "
        "`provider@ukma.edu.ua`, `admin@ukma.edu.ua`; пароль — значення "
        "`SEED_USER_PASSWORD` з вашого `.env`.\n\n"
        "Невірні email або пароль → `401`; заблокований користувач → `403`."
    ),
    responses=error_responses(401, 403, 422),
)
def issue_token(
    credentials: TokenRequest,
    session: Annotated[Session, Depends(get_session)],
) -> TokenOut:
    user = session.exec(
        select(User).where(func.lower(User.email) == credentials.email.lower())
    ).first()

    if user is None:
        verify_dummy_password(credentials.password)  # однаковий час відповіді
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=_INVALID_CREDENTIALS)
    if not verify_password(credentials.password, user.password_hash):
        # Одне повідомлення для невірного email і пароля: не підказуємо, що саме не так.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=_INVALID_CREDENTIALS)
    if user.is_blocked:
        # Лише після перевірки пароля: інакше 403 видавав би, що такий email існує.
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Обліковий запис заблоковано")

    return _token_for(user)


@router.get(
    "/me",
    response_model=UserOut,
    summary="Хто я",
    description="Повертає користувача, якому належить токен. "
    "Зручно перевірити, чи працює **Authorize**.",
    responses=error_responses(401),
)
async def read_me(current_user: CurrentUser) -> UserOut:
    return current_user
