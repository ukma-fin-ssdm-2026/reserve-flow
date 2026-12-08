"""Відправка email-сповіщень для TC-010 (підтвердження бронювання) і TC-027 (блокування).

Підтримує два способи доставки через змінні оточення:
1. Resend HTTPS API (`RESEND_API_KEY`) — рекомендовано для Render Free Tier (вихідні SMTP-порти
   на безкоштовному тарифі заблоковані, а HTTPS 443 працює).
2. SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`) — для Gmail / Brevo / локально.

Якщо жоден транспорт не налаштовано (наприклад, у тестах чи локально), лист логується без
зовнішнього виклику. Будь-яка помилка доставки має тайм-аут 5 с, не зриває основний запит
(контрольована деградація) і фіксується в `AuditLog` як `NotificationFailed` (`actor_type=System`).
"""

import logging
import os
import smtplib
from email.message import EmailMessage
from uuid import UUID

import httpx
from sqlmodel import Session

from models import ActorType, AuditAction, AuditLog, EntityType

logger = logging.getLogger("reserve_flow.email")

EMAIL_TIMEOUT_S = 5.0
RESEND_API_URL = "https://api.resend.com/emails"
DEFAULT_EMAIL_FROM = "Reserve Flow <onboarding@resend.dev>"


def is_valid_email_address(address: str | None) -> bool:
    """Перевіряє, що рядок є синтаксично коректним email без переносів рядків."""
    if not address or not isinstance(address, str):
        return False
    cleaned = address.strip()
    if not cleaned or len(cleaned) > 254 or any(ch.isspace() for ch in cleaned):
        return False
    local, sep, domain = cleaned.partition("@")
    if not sep or not local or not domain or "@" in domain:
        return False
    labels = domain.split(".")
    return len(labels) >= 2 and all(labels)


def _send_via_resend(api_key: str, sender: str, to_email: str, subject: str, body: str) -> None:
    response = httpx.post(
        RESEND_API_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"from": sender, "to": [to_email], "subject": subject, "text": body},
        timeout=EMAIL_TIMEOUT_S,
    )
    response.raise_for_status()


def _send_via_smtp(host: str, sender: str, to_email: str, subject: str, body: str) -> None:
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "").strip()
    secret = os.getenv("SMTP_PASSWORD", "")

    message = EmailMessage()
    message["From"] = sender
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(host, port, timeout=EMAIL_TIMEOUT_S) as client:
        client.ehlo()
        if port == 587:
            client.starttls()
            client.ehlo()
        if user and secret:
            client.login(user, secret)
        client.send_message(message)


def _deliver_email(to_email: str, subject: str, body: str) -> None:
    sender = os.getenv("EMAIL_FROM", DEFAULT_EMAIL_FROM).strip() or DEFAULT_EMAIL_FROM
    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    smtp_host = os.getenv("SMTP_HOST", "").strip()

    if resend_key:
        _send_via_resend(resend_key, sender, to_email, subject, body)
        return
    if smtp_host:
        _send_via_smtp(smtp_host, sender, to_email, subject, body)
        return

    logger.info("Email skipped (no RESEND_API_KEY/SMTP_HOST configured): to=%s", to_email)


def _record_delivery_failure(session: Session, entity_id: UUID, detail: str) -> None:
    try:
        session.add(
            AuditLog(
                actor_type=ActorType.SYSTEM,
                user_id=None,
                action=AuditAction.NOTIFICATION_FAILED,
                entity_type=EntityType.NOTIFICATION,
                entity_id=entity_id,
                details=detail[:500],
            )
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("Failed to write NotificationFailed audit log for %s", entity_id)


def notify_user_by_email(
    session: Session,
    *,
    to_email: str,
    subject: str,
    body: str,
    entity_id: UUID,
) -> bool:
    """Надсилає email користувачу з контрольованою деградацією.

    Невалідний email пропускається без помилки; збій поштового сервісу логується і записується
    в `AuditLog` (`NotificationFailed`), не перериваючи основну операцію.
    """
    if not is_valid_email_address(to_email):
        logger.warning("Skipping email notification: invalid recipient address format")
        return False

    try:
        _deliver_email(to_email.strip(), subject, body)
        return True
    except (httpx.HTTPError, smtplib.SMTPException, OSError, ValueError) as exc:
        detail = f"Email delivery failed ({type(exc).__name__})"
        logger.warning("%s for entity %s", detail, entity_id)
        _record_delivery_failure(session, entity_id, detail)
        return False


# Використання ШІ: модуль доставки email підготовлено за допомогою ШІ Gemini;
# перевірено учасником команди.
