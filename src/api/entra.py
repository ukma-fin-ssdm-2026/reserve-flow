"""Вхід через Microsoft Entra ID університету (FR-001, SEC-001).

Фронтенд перенаправляє користувача на сторінку входу Microsoft, отримує підписаний
`id_token` і передає його сюди. Бекенд сам перевіряє токен: підпис ключами Microsoft
(JWKS), алгоритм RS256, `aud` (наш застосунок), `iss` і `tid` (тенант НаУКМА), строк дії
і nonce. Лише після цього довіряємо email і імені з токена: пошту вже підтвердив
Microsoft, тож вигадану адресу `@ukma.edu.ua` так не ввести.

Вхід вмикається змінною ENTRA_CLIENT_ID (ID застосунку з реєстрації в Entra ID).
Без неї кінцева точка повертає 503, а кнопка у вебінтерфейсі не показується.
Значення не секретні: вони й так потрапляють у браузер.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

import jwt

# Тенант НаУКМА: поле issuer у
# https://login.microsoftonline.com/ukma.edu.ua/v2.0/.well-known/openid-configuration
UKMA_TENANT_ID = "b8cbfe43-c90c-4bea-84ae-be5d6d8a5f52"
ALLOWED_EMAIL_DOMAIN = "ukma.edu.ua"
AUTHORITY_HOST = "https://login.microsoftonline.com"


class MicrosoftLoginDisabled(Exception):
    """ENTRA_CLIENT_ID не задано (-> 503)."""


class InvalidMicrosoftToken(Exception):
    """Токен не пройшов перевірку (-> 401)."""


class EmailDomainNotAllowed(Exception):
    """Акаунт не з домену університету (-> 403)."""


@dataclass(frozen=True)
class EntraConfig:
    tenant_id: str
    client_id: str

    @property
    def issuer(self) -> str:
        return f"{AUTHORITY_HOST}/{self.tenant_id}/v2.0"

    @property
    def jwks_uri(self) -> str:
        return f"{AUTHORITY_HOST}/{self.tenant_id}/discovery/v2.0/keys"


@dataclass(frozen=True)
class MicrosoftIdentity:
    email: str
    full_name: str


def get_config() -> EntraConfig | None:
    """Читається під час виклику: вмикання не потребує перезбирання коду."""
    client_id = os.getenv("ENTRA_CLIENT_ID", "").strip()
    if not client_id:
        return None
    tenant_id = os.getenv("ENTRA_TENANT_ID", "").strip() or UKMA_TENANT_ID
    return EntraConfig(tenant_id=tenant_id, client_id=client_id)


@lru_cache(maxsize=4)
def _jwks_client(jwks_uri: str) -> jwt.PyJWKClient:
    # PyJWKClient кешує ключі; при невідомому kid (ротація ключів) завантажує їх заново.
    return jwt.PyJWKClient(jwks_uri, cache_keys=True, lifespan=3600, timeout=10)


def _signing_key(token: str, config: EntraConfig):
    return _jwks_client(config.jwks_uri).get_signing_key_from_jwt(token).key


def verify_id_token(id_token: str, nonce: str) -> MicrosoftIdentity:
    """Перевіряє id_token від Microsoft і повертає підтверджені email та ім'я."""
    config = get_config()
    if config is None:
        raise MicrosoftLoginDisabled()

    try:
        claims = jwt.decode(
            id_token,
            _signing_key(id_token, config),
            algorithms=["RS256"],  # явно: alg=none чи HS256 з публічним ключем відхиляються
            audience=config.client_id,
            issuer=config.issuer,
            options={"require": ["exp", "iat", "aud", "iss", "tid", "nonce"]},
            leeway=60,
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise InvalidMicrosoftToken(str(exc)) from exc

    if claims["tid"] != config.tenant_id:
        raise InvalidMicrosoftToken("Токен виданий іншою організацією")
    if claims["nonce"] != nonce:
        # nonce генерує браузер перед входом: чужий перехоплений токен не підійде.
        raise InvalidMicrosoftToken("nonce не збігається")

    email = (claims.get("email") or claims.get("preferred_username") or "").strip().lower()
    if email.rpartition("@")[2] != ALLOWED_EMAIL_DOMAIN:
        raise EmailDomainNotAllowed(email)

    full_name = (claims.get("name") or "").strip()
    if len(full_name) < 2:
        parts = (claims.get("given_name"), claims.get("family_name"))
        full_name = " ".join(p.strip() for p in parts if p and p.strip()) or email
    return MicrosoftIdentity(email=email, full_name=full_name[:100])


# Використання ШІ: код написано за допомогою ШІ Claude.
