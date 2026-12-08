"""Схеми відповідей і запитів для внутрішніх сповіщень користувача (US-004, TC-010)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from models import UserNotificationType


class UserNotificationOut(BaseModel):
    """Внутрішнє сповіщення клієнта про підтвердження або відхилення бронювання."""

    id: UUID = Field(..., description="ID сповіщення")
    booking_id: UUID | None = Field(None, description="ID пов'язаного бронювання")
    event_type: UserNotificationType = Field(..., description="Тип події сповіщення")
    message_ua: str = Field(..., description="Текст сповіщення українською")
    message_en: str = Field(..., description="Notification text in English")
    is_read: bool = Field(..., description="Чи прочитано сповіщення")
    created_at: datetime = Field(..., description="Час створення в UTC")


class NotificationReadUpdate(BaseModel):
    """Оновлення статусу прочитання сповіщення (D-03)."""

    is_read: bool = Field(True, description="Позначити прочитаним (`true`) або непрочитаним")


# Використання ШІ: схеми підготовлено за допомогою ШІ Gemini; перевірено учасником команди.
