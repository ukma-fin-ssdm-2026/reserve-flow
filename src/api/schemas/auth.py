"""Схеми автентифікації (ADR-003, L5-12)."""

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator


class Role(str, Enum):
    """Ролі користувачів (docs/architecture/data-model.md, User.role)."""

    CLIENT = "Client"
    PROVIDER = "Provider"
    ADMIN = "Admin"


class TokenRequest(BaseModel):
    """Облікові дані користувача."""

    email: EmailStr = Field(
        ...,
        description="Email користувача",
        examples=["client@ukma.edu.ua"],
    )
    password: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Пароль",
        examples=["your-password"],
    )


# Ім'я користувача: пробіли на краях обрізаються, далі 2–100 символів
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]

_PASSWORD_RULES_TEXT = (
    "щонайменше 8 символів, хоча б одна літера й одна цифра, "
    "не більше 72 байтів у UTF-8 (обмеження bcrypt)"
)
ALLOWED_EMAIL_DOMAIN = "@ukma.edu.ua"


class RegisterRequest(BaseModel):
    """Дані для самостійної реєстрації (FR-001)."""

    email: EmailStr = Field(
        ...,
        description=(
            "Корпоративний email домену `@ukma.edu.ua`; "
            "має бути унікальним (без урахування регістру)"
        ),
        examples=["student@ukma.edu.ua"],
    )
    full_name: FullName = Field(
        ..., description="Ім'я та прізвище (2–100 символів)", examples=["Олена Петренко"]
    )
    password: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description=f"Пароль: {_PASSWORD_RULES_TEXT}",
        examples=["your-password1"],
    )
    # Адміністратора самостійно зареєструвати не можна: лише клієнт або постачальник.
    role: Literal[Role.CLIENT, Role.PROVIDER] = Field(
        Role.CLIENT,
        description="Роль нового користувача: `Client` (за замовчуванням) або `Provider`",
        examples=["Client"],
    )

    @model_validator(mode="after")
    def _check_email_domain(self) -> "RegisterRequest":
        if not self.email.lower().endswith(ALLOWED_EMAIL_DOMAIN):
            raise ValueError("Реєстрація дозволена лише з корпоративною поштою @ukma.edu.ua")
        return self


class MicrosoftLoginRequest(BaseModel):
    """id_token від Microsoft Entra ID і nonce, з яким браузер почав вхід."""

    id_token: str = Field(
        ...,
        min_length=1,
        max_length=16384,
        description="Підписаний `id_token`, який Microsoft повернув після входу",
        examples=["<header>.<payload>.<signature>"],
    )
    nonce: str = Field(
        ...,
        min_length=16,
        max_length=128,
        description="Випадковий рядок, який браузер передав Microsoft перед входом",
        examples=["3f1c0a9b7e2d4c6f8a1b"],
    )


class MicrosoftLoginConfig(BaseModel):
    """Публічні параметри входу через Microsoft для фронтенду."""

    enabled: bool = Field(..., description="Чи ввімкнено вхід через Microsoft", examples=[True])
    tenant_id: str | None = Field(
        None,
        description="ID тенанта Entra ID (НаУКМА)",
        examples=["b8cbfe43-c90c-4bea-84ae-be5d6d8a5f52"],
    )
    client_id: str | None = Field(
        None,
        description="ID застосунку в Entra ID",
        examples=["00000000-0000-0000-0000-000000000000"],
    )


class UserOut(BaseModel):
    """Публічні дані поточного користувача."""

    id: str = Field(
        ..., description="ID користувача", examples=["11111111-1111-4111-8111-111111111111"]
    )
    email: EmailStr = Field(..., description="Email", examples=["client@ukma.edu.ua"])
    full_name: str = Field(..., description="Ім'я", examples=["Тестовий Клієнт"])
    role: Role = Field(..., description="Роль", examples=["Client"])
    notifications_enabled: bool = Field(
        True,
        description="Чи надсилати нагадування про бронювання (FR-014)",
        examples=[True],
    )


class AdminUserOut(BaseModel):
    """Дані користувача для панелі адміністратора (US-008, FR-012)."""

    id: str = Field(
        ..., description="ID користувача", examples=["11111111-1111-4111-8111-111111111111"]
    )
    email: EmailStr = Field(..., description="Email", examples=["client@ukma.edu.ua"])
    full_name: str = Field(..., description="Ім'я", examples=["Тестовий Клієнт"])
    role: Role = Field(..., description="Роль", examples=["Client"])
    is_blocked: bool = Field(..., description="Чи заблоковано обліковий запис")


class UserBlockUpdate(BaseModel):
    """Запит адміністратора на блокування або розблокування користувача (US-008, D-03)."""

    is_blocked: bool = Field(..., description="Новий статус блокування: `true` або `false`")
    reason: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=500)] = Field(
        None, description="Необов'язкова причина блокування для журналу аудиту"
    )


class ProfileUpdate(BaseModel):
    """Зміна власного профілю (FR-017). Передаються лише поля, які треба змінити.

    Email і роль тут змінити не можна: email — логін (зміна потребує підтвердження),
    роль самому собі не підвищують.
    """

    full_name: FullName | None = Field(
        None, description="Нове ім'я та прізвище (2–100 символів)", examples=["Олена Петренко"]
    )
    notifications_enabled: bool | None = Field(
        None, description="Отримувати нагадування про бронювання (FR-014)", examples=[False]
    )

    @model_validator(mode="after")
    def _at_least_one_field(self) -> "ProfileUpdate":
        if self.full_name is None and self.notifications_enabled is None:
            raise ValueError("Передайте хоча б одне поле: full_name або notifications_enabled")
        return self


class PasswordChange(BaseModel):
    """Зміна власного пароля (FR-017)."""

    current_password: str = Field(
        ..., min_length=1, max_length=128, description="Поточний пароль", examples=["old-pass1"]
    )
    new_password: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description=f"Новий пароль: {_PASSWORD_RULES_TEXT}",
        examples=["new-pass2"],
    )


class TokenOut(BaseModel):
    """Відповідь з токеном доступу."""

    access_token: str = Field(
        ...,
        description="JWT для заголовка `Authorization: Bearer <токен>`",
        examples=["<header>.<payload>.<signature>"],
    )
    token_type: str = Field("bearer", description="Тип токена", examples=["bearer"])
    expires_in: int = Field(
        1800,
        description="Час життя токена в секундах (ACCESS_TOKEN_EXPIRE_MINUTES)",
        examples=[1800],
    )
    user: UserOut
