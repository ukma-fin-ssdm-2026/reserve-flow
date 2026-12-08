"""Автентифікація і власний акаунт (ADR-003, L5-12, FR-001, FR-017).

/register, /token і /microsoft — єдині кінцеві точки, доступні без токена
(default deny, Лекція 5).
/me — профіль поточного користувача: перегляд, зміна імені й сповіщень, зміна пароля.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, func, select

from config import API_PREFIX
import entra
from db import get_session
from deps import CurrentUser, to_user_out
from errors import AppError, ErrorCode, ErrorDetail, error_responses
from models import Role as UserRole
from models import User
from schemas.auth import (
    MicrosoftLoginConfig,
    MicrosoftLoginRequest,
    PasswordChange,
    ProfileUpdate,
    RegisterRequest,
    TokenOut,
    TokenRequest,
    UserOut,
)
from security import (
    access_token_ttl,
    create_access_token,
    verify_dummy_password,
    verify_password,
)
from services.exceptions import EmailAlreadyUsed, InvalidCurrentPassword, WeakPassword
from services.users import (
    change_password,
    get_or_create_microsoft_user,
    register_user,
    update_profile,
)

router = APIRouter(prefix=f"{API_PREFIX}/auth", tags=["auth"])

_INVALID_CREDENTIALS = "Невірний email або пароль"

# Пояснення до кодів security.validate_password_strength для details помилки 422
_PASSWORD_ISSUES = {
    "too_short": "Пароль має містити щонайменше 8 символів",
    "no_digit": "Пароль має містити хоча б одну цифру",
    "no_letter": "Пароль має містити хоча б одну літеру",
    "too_long": "Пароль задовгий: не більше 72 байтів у UTF-8",
}


def _weak_password_error(exc: WeakPassword, field: str) -> AppError:
    return AppError(
        422,
        ErrorCode.VALIDATION_ERROR,
        "Пароль недостатньо надійний",
        details=[
            ErrorDetail(field=field, issue=_PASSWORD_ISSUES.get(code, code))
            for code in exc.problems
        ],
    )


def _token_for(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(str(user.id), user.role.value, user.password_hash),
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
        "Дозволена лише корпоративна пошта домену `@ukma.edu.ua`. "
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
        raise _weak_password_error(exc, "password") from None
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
    "/microsoft/config",
    response_model=MicrosoftLoginConfig,
    summary="Параметри входу через Microsoft",
    description=(
        "Публічні параметри для фронтенду: чи ввімкнено вхід через Microsoft Entra ID "
        "університету, ID тенанта і застосунку. Вхід вмикається змінною `ENTRA_CLIENT_ID`."
    ),
)
def microsoft_config() -> MicrosoftLoginConfig:
    config = entra.get_config()
    if config is None:
        return MicrosoftLoginConfig(enabled=False)
    return MicrosoftLoginConfig(
        enabled=True, tenant_id=config.tenant_id, client_id=config.client_id
    )


@router.post(
    "/microsoft",
    response_model=TokenOut,
    summary="Увійти через Microsoft (корпоративна пошта НаУКМА)",
    description=(
        "Приймає `id_token`, який Microsoft Entra ID повернув після входу, і nonce, "
        "з яким браузер почав вхід. Сервер перевіряє підпис токена ключами Microsoft, "
        "застосунок (`aud`), тенант НаУКМА (`iss`, `tid`), строк дії і nonce, а пошта має "
        "бути `@ukma.edu.ua`. Ім'я береться з токена.\n\n"
        "Якщо користувача з цією поштою ще немає, створюється клієнт (`Client`) без "
        "пароля. Роль постачальника призначає адміністратор.\n\n"
        "Невалідний токен → `401`; пошта не з домену університету або акаунт "
        "заблоковано → `403`; вхід через Microsoft не налаштовано → `503`."
    ),
    responses=error_responses(401, 403, 422, 503),
)
def microsoft_login(
    data: MicrosoftLoginRequest,
    session: Annotated[Session, Depends(get_session)],
) -> TokenOut:
    try:
        identity = entra.verify_id_token(data.id_token, data.nonce)
    except entra.MicrosoftLoginDisabled:
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            ErrorCode.SERVICE_UNAVAILABLE,
            "Вхід через Microsoft не налаштовано на цьому сервері",
        ) from None
    except entra.InvalidMicrosoftToken:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail="Не вдалося перевірити вхід через Microsoft"
        ) from None
    except entra.EmailDomainNotAllowed:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Увійти можна лише з корпоративною поштою @ukma.edu.ua",
        ) from None

    user = get_or_create_microsoft_user(session, email=identity.email, full_name=identity.full_name)
    if user.is_blocked:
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


@router.patch(
    "/me",
    response_model=UserOut,
    summary="Змінити свій профіль",
    description=(
        "Змінює ім'я (`full_name`) та / або налаштування нагадувань "
        "(`notifications_enabled`, FR-014) поточного користувача. Передайте лише поля, "
        "які треба змінити; хоча б одне обов'язкове.\n\n"
        "Email і роль змінити не можна. Некоректні дані → `422 VALIDATION_ERROR`."
    ),
    responses=error_responses(401, 422),
)
def patch_me(
    data: ProfileUpdate,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> UserOut:
    user = update_profile(
        session,
        UUID(current_user.id),
        full_name=data.full_name,
        notifications_enabled=data.notifications_enabled,
    )
    return to_user_out(user)


@router.post(
    "/me/password",
    response_model=TokenOut,
    summary="Змінити пароль",
    description=(
        "Змінює пароль поточного користувача після перевірки поточного пароля.\n\n"
        "Усі раніше видані токени цього користувача (на всіх пристроях) одразу "
        "перестають діяти — `401`. У відповіді — новий токен для поточної сесії.\n\n"
        "Невірний поточний пароль → `400 INVALID_CURRENT_PASSWORD`; "
        "новий пароль не відповідає правилам → `422 VALIDATION_ERROR`."
    ),
    responses=error_responses(400, 401, 422),
)
def post_my_password(
    data: PasswordChange,
    current_user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
) -> TokenOut:
    try:
        user = change_password(
            session,
            UUID(current_user.id),
            current_password=data.current_password,
            new_password=data.new_password,
        )
    except InvalidCurrentPassword:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            ErrorCode.INVALID_CURRENT_PASSWORD,
            "Поточний пароль невірний",
        ) from None
    except WeakPassword as exc:
        raise _weak_password_error(exc, "new_password") from None
    return _token_for(user)
