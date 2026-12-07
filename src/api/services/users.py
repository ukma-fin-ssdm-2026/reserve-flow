"""User & Auth Service: реєстрація користувача (FR-001, HLD 4.2.2)."""

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from models import Role, User
from security import hash_password, validate_password_strength
from services.exceptions import EmailAlreadyUsed, WeakPassword

# Ролі, які можна обрати під час самостійної реєстрації. Адміністратора — ні.
SELF_REGISTRATION_ROLES = frozenset({Role.CLIENT, Role.PROVIDER})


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

    problems = validate_password_strength(password)
    if problems:
        raise WeakPassword(problems)

    normalized_email = email.lower()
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


# Використання ШІ: код написано за допомогою ШІ Claude.
