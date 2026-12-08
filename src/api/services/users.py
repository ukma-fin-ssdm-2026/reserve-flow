"""User & Auth Service: реєстрація (FR-001) і керування власним акаунтом (FR-017), HLD 4.2.2."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from models import ActorType, AuditAction, AuditLog, EntityType, Role, User, UserNotification
from security import hash_password, validate_password_strength, verify_password
from services.bookings import reject_pending_bookings_of_provider
from services.exceptions import (
    CannotBlockAdmin,
    EmailAlreadyUsed,
    InvalidCurrentPassword,
    UserNotFound,
    WeakPassword,
)

# Ролі, які можна обрати під час самостійної реєстрації. Адміністратора — ні.
SELF_REGISTRATION_ROLES = frozenset({Role.CLIENT, Role.PROVIDER})
ALLOWED_EMAIL_DOMAIN = "@ukma.edu.ua"


def email_exists(session: Session, email: str) -> bool:
    statement = select(User.id).where(func.lower(User.email) == email.lower())
    return session.exec(statement).first() is not None


def register_user(
    session: Session, *, email: str, full_name: str, password: str, role: Role
) -> User:
    """Створює користувача з bcrypt-хешем пароля і повертає його.

    Email зберігається в нижньому регістрі: вхід (routes/auth.py) теж порівнює
    email без урахування регістру, тож Client@x і client@x — один акаунт.
    """
    if role not in SELF_REGISTRATION_ROLES:
        # Схема RegisterRequest це вже відсікає; перевірка тут — на випадок іншого виклику.
        raise ValueError(f"Роль {role.value} не можна обрати під час реєстрації")

    _check_strength(password)

    normalized_email = email.lower()
    if not normalized_email.endswith(ALLOWED_EMAIL_DOMAIN):
        raise ValueError("Реєстрація дозволена лише з корпоративною поштою @ukma.edu.ua")
    if email_exists(session, normalized_email):
        raise EmailAlreadyUsed(normalized_email)

    user = User(
        email=normalized_email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        # Два одночасні запити з тим самим email: другий упирається в UNIQUE(email).
        session.rollback()
        raise EmailAlreadyUsed(normalized_email) from None
    session.refresh(user)
    return user


# Користувачі, що входять лише через Microsoft, не мають пароля: такий хеш
# не перевіряється жодним паролем (security.verify_password -> False).
NO_LOGIN_HASH = "!no-login"


def get_or_create_microsoft_user(session: Session, *, email: str, full_name: str) -> User:
    """Повертає користувача з цим email або створює клієнта (вхід через Microsoft).

    Email уже підтвердив Microsoft (entra.verify_id_token), тож існуючий акаунт
    з тією самою поштою належить цій людині. Роль нового користувача — лише Client:
    постачальника призначає адміністратор, а не сам користувач.
    """
    normalized_email = email.lower()
    user = session.exec(select(User).where(func.lower(User.email) == normalized_email)).first()
    if user is not None:
        return user

    user = User(
        email=normalized_email,
        full_name=full_name,
        password_hash=NO_LOGIN_HASH,
        role=Role.CLIENT,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        # Два одночасні перші входи: другий бере акаунт, створений першим.
        session.rollback()
        return session.exec(select(User).where(func.lower(User.email) == normalized_email)).one()
    session.refresh(user)
    return user


def _check_strength(password: str) -> None:
    problems = validate_password_strength(password)
    if problems:
        raise WeakPassword(problems)


def update_profile(
    session: Session,
    user_id: UUID,
    *,
    full_name: str | None = None,
    notifications_enabled: bool | None = None,
) -> User:
    """Змінює ім'я та / або налаштування сповіщень. None — поле не змінюється.

    Email і роль тут свідомо не змінюються (FR-017).
    """
    user = session.get(User, user_id)
    if full_name is not None:
        user.full_name = full_name
    if notifications_enabled is not None:
        user.notifications_enabled = notifications_enabled
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def change_password(
    session: Session, user_id: UUID, *, current_password: str, new_password: str
) -> None:
    """Змінює пароль лише після перевірки поточного: викрадений токен сам по собі
    не дає змінити пароль і перехопити акаунт."""
    user = session.get(User, user_id)
    if not verify_password(current_password, user.password_hash):
        raise InvalidCurrentPassword()
    _check_strength(new_password)
    user.password_hash = hash_password(new_password)
    session.add(user)
    session.commit()


def set_user_blocked(
    session: Session,
    user_id: UUID,
    *,
    is_blocked: bool,
    admin_id: UUID,
    reason: str | None = None,
) -> tuple[User, list[UserNotification]]:
    """Блокує або розблоковує обліковий запис користувача й записує AuditLog (US-008, FR-012).

    Блокування постачальника заморожує його приміщення (див. `services.rooms.provider_not_blocked`)
    і в тій самій транзакції відхиляє бронювання `Pending` у них. Повертає користувача та
    сповіщення відхиленим клієнтам — для email після commit.
    """
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFound(str(user_id))
    if user.id == admin_id or user.role == Role.ADMIN:
        raise CannotBlockAdmin(str(user_id))

    action = AuditAction.USER_BLOCKED if is_blocked else AuditAction.USER_UNBLOCKED
    rejected: list[UserNotification] = []
    try:
        if is_blocked and not user.is_blocked and user.role == Role.PROVIDER:
            rejected = reject_pending_bookings_of_provider(session, user.id, admin_id)
        user.is_blocked = is_blocked
        session.add(user)
        session.add(
            AuditLog(
                actor_type=ActorType.USER,
                user_id=admin_id,
                action=action,
                entity_type=EntityType.USER,
                entity_id=user.id,
                details=reason,
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(user)
    return user, rejected


# Використання ШІ: код написано за допомогою ШІ Claude.
