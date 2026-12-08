"""Тести сповіщень (email + in-app) для TC-010 (US-004, FR-010) і TC-027 (US-008, FR-012)."""

import smtplib
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import httpx
import pytest
from sqlmodel import Session, select

from conftest import auth
from mocks import BOOKING_1_ID, SLOT_1_ID, USER_CLIENT_ID
from models import ActorType, AuditAction, AuditLog, User
from services.email import is_valid_email_address, notify_user_by_email

pytestmark = pytest.mark.req("US-004", "US-008", "FR-010", "FR-012", "FR-014", "FR-002", "SEC-001")

CLIENT = auth("client")
PROVIDER = auth("provider")
ADMIN = auth("admin")


# --- TC-010: підтвердження та відхилення заявки створює сповіщення й шле email ------------


def test_confirm_booking_creates_notification_and_sends_email(client, monkeypatch):
    sent: list[dict] = []

    def fake_resend(api_key, sender, to_email, subject, body):
        sent.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr("services.email._send_via_resend", fake_resend)

    # Постачальник підтверджує заявку з seed (BOOKING_1_ID, Pending)
    r = client.patch(
        f"/api/v1/bookings/{BOOKING_1_ID}",
        headers=PROVIDER,
        json={"status": "Confirmed"},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "Confirmed"

    # 1. Надіслано email клієнту
    assert len(sent) == 1
    assert sent[0]["to"] == "client@ukma.edu.ua"
    assert "підтверджено" in sent[0]["subject"].lower()
    assert "Аудиторія 1-225" in sent[0]["body"]

    # 2. Внутрішнє сповіщення з'явилося в GET /api/v1/notifications клієнта
    inbox = client.get("/api/v1/notifications", headers=CLIENT).json()
    assert inbox["pagination"]["total"] == 1
    item = inbox["items"][0]
    assert item["booking_id"] == BOOKING_1_ID
    assert item["event_type"] == "BookingConfirmed"
    assert item["is_read"] is False
    assert "Аудиторія 1-225" in item["message_ua"]
    assert "Room 1-225" in item["message_en"]

    # Інший користувач не може змінити чуже сповіщення (403) і не бачить його у своєму списку
    assert client.get("/api/v1/notifications", headers=PROVIDER).json()["items"] == []
    assert (
        client.patch(
            f"/api/v1/notifications/{item['id']}",
            headers=PROVIDER,
            json={"is_read": True},
        ).status_code
        == 403
    )

    # Клієнт позначає сповіщення прочитаним -> unread_only=true стає порожнім
    marked = client.patch(
        f"/api/v1/notifications/{item['id']}",
        headers=CLIENT,
        json={"is_read": True},
    )
    assert marked.status_code == 200
    assert marked.json()["is_read"] is True
    assert (
        client.get("/api/v1/notifications", headers=CLIENT, params={"unread_only": True}).json()[
            "items"
        ]
        == []
    )


def test_reject_booking_sends_notification_with_reason_and_respects_opt_out(
    client, db_engine, monkeypatch
):
    sent: list[dict] = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr(
        "services.email._send_via_resend",
        lambda _k, _s, to, subj, body: sent.append({"to": to, "subject": subj, "body": body}),
    )

    # Відхилення з причиною -> клієнт отримує сповіщення з причиною
    r = client.patch(
        f"/api/v1/bookings/{BOOKING_1_ID}",
        headers=PROVIDER,
        json={"status": "Rejected", "reason": "Аудиторія на ремонті"},
    )
    assert r.status_code == 200
    assert len(sent) == 1
    assert "Аудиторія на ремонті" in sent[0]["body"]

    # Клієнт вимикає сповіщення у профілі (FR-014 / FR-017)
    with Session(db_engine) as s:
        user = s.get(User, UUID(USER_CLIENT_ID))
        user.notifications_enabled = False
        s.add(user)
        s.commit()

    # Нове бронювання + підтвердження -> сповіщення НЕ створюється і email НЕ надсилається
    created = client.post(
        "/api/v1/bookings",
        headers=CLIENT,
        json={"slot_id": SLOT_1_ID, "purpose": "Зустріч без сповіщень"},
    )
    assert created.status_code == 201
    booking_id = created.json()["id"]

    sent.clear()
    confirm = client.patch(
        f"/api/v1/bookings/{booking_id}",
        headers=PROVIDER,
        json={"status": "Confirmed"},
    )
    assert confirm.status_code == 200
    assert sent == []
    # У списку лишилося лише перше сповіщення (відхилення)
    assert client.get("/api/v1/notifications", headers=CLIENT).json()["pagination"]["total"] == 1


# --- TC-027: блокування / розблокування користувача надсилає email -------------------------


def test_admin_block_and_unblock_sends_email_even_if_reminders_disabled(
    client, db_engine, monkeypatch
):
    sent: list[dict] = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.setattr(
        "services.email._send_via_resend",
        lambda _k, _s, to, subj, body: sent.append({"to": to, "subject": subj, "body": body}),
    )

    # Навіть якщо клієнт вимкнув нагадування, повідомлення про блокування акаунта надсилається
    with Session(db_engine) as s:
        user = s.get(User, UUID(USER_CLIENT_ID))
        user.notifications_enabled = False
        s.add(user)
        s.commit()

    r_block = client.patch(
        f"/api/v1/admin/users/{USER_CLIENT_ID}",
        headers=ADMIN,
        json={"is_blocked": True, "reason": "Спам-заявки"},
    )
    assert r_block.status_code == 200
    assert len(sent) == 1
    assert sent[0]["to"] == "client@ukma.edu.ua"
    assert "заблоковано" in sent[0]["body"].lower()
    assert "blocked" in sent[0]["body"].lower()
    assert "Спам-заявки" in sent[0]["body"]

    r_unblock = client.patch(
        f"/api/v1/admin/users/{USER_CLIENT_ID}",
        headers=ADMIN,
        json={"is_blocked": False},
    )
    assert r_unblock.status_code == 200
    assert len(sent) == 2
    assert "розблоковано" in sent[1]["body"].lower()
    assert "unblocked" in sent[1]["body"].lower()


# --- Надійність доставки email: невалідна пошта, Resend, SMTP, збій -> NotificationFailed --


def test_notifications_auth_and_not_found(client):
    assert client.get("/api/v1/notifications").status_code == 401
    assert (
        client.patch(
            f"/api/v1/notifications/{uuid4()}",
            headers=CLIENT,
            json={"is_read": True},
        ).status_code
        == 404
    )


def test_invalid_email_is_skipped_and_delivery_error_does_not_break_confirmation(
    client, db_engine, monkeypatch
):
    assert is_valid_email_address("student@ukma.edu.ua") is True
    assert is_valid_email_address("bad-email") is False
    assert is_valid_email_address("a@b.com\r\nBcc: x@y.com") is False
    assert is_valid_email_address(None) is False

    with Session(db_engine) as s:
        assert (
            notify_user_by_email(
                s, to_email="not-valid", subject="Test", body="Hi", entity_id=uuid4()
            )
            is False
        )

    # Імітуємо таймаут зовнішнього поштового сервісу (Resend)
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret

    def boom(*_args, **_kwargs):
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr("services.email.httpx.post", boom)

    # Підтвердження бронювання все одно успішне (200), а збій записано в AuditLog (System)
    r = client.patch(
        f"/api/v1/bookings/{BOOKING_1_ID}",
        headers=PROVIDER,
        json={"status": "Confirmed"},
    )
    assert r.status_code == 200

    with Session(db_engine) as s:
        failed = s.exec(
            select(AuditLog).where(AuditLog.action == AuditAction.NOTIFICATION_FAILED)
        ).all()
        assert len(failed) == 1
        assert failed[0].actor_type == ActorType.SYSTEM
        assert failed[0].user_id is None


def test_smtp_and_resend_transports(db_engine, monkeypatch):
    # 1. Resend transport
    monkeypatch.setenv("RESEND_API_KEY", "re_test_key")  # pragma: allowlist secret
    monkeypatch.delenv("SMTP_HOST", raising=False)
    mock_resp = MagicMock()
    mock_post = MagicMock(return_value=mock_resp)
    monkeypatch.setattr("services.email.httpx.post", mock_post)

    with Session(db_engine) as s:
        ok = notify_user_by_email(
            s, to_email="student@ukma.edu.ua", subject="Subj", body="Text", entity_id=uuid4()
        )
    assert ok is True
    mock_post.assert_called_once()
    mock_resp.raise_for_status.assert_called_once()

    # 2. SMTP transport + помилка SMTP
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "bot@ukma.edu.ua")
    monkeypatch.setenv("SMTP_PASSWORD", "test-smtp-pass")  # pragma: allowlist secret

    smtp_instance = MagicMock()
    smtp_ctx = MagicMock()
    smtp_ctx.__enter__.return_value = smtp_instance
    monkeypatch.setattr("services.email.smtplib.SMTP", MagicMock(return_value=smtp_ctx))

    with Session(db_engine) as s:
        assert (
            notify_user_by_email(
                s, to_email="student@ukma.edu.ua", subject="Subj", body="Text", entity_id=uuid4()
            )
            is True
        )
    smtp_instance.starttls.assert_called_once()
    smtp_instance.login.assert_called_once()
    smtp_instance.send_message.assert_called_once()

    smtp_instance.send_message.side_effect = smtplib.SMTPException("refused")
    with Session(db_engine) as s:
        assert (
            notify_user_by_email(
                s, to_email="student@ukma.edu.ua", subject="Subj", body="Text", entity_id=uuid4()
            )
            is False
        )


# Використання ШІ: тести підготовлено за допомогою ШІ Gemini
# за сценаріями TC-010 і TC-027;
# перевірено та затверджено учасником команди.
