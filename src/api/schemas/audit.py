"""Схеми відповідей для системного журналу аудиту (FR-013, US-002)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from models import ActorType, AuditAction, EntityType


class AuditLogOut(BaseModel):
    """Запис системного журналу аудиту для панелі адміністратора."""

    id: UUID = Field(..., description="Унікальний ID запису журналу")
    actor_type: ActorType = Field(..., description="Ініціатор дії: User або System")
    user_id: UUID | None = Field(None, description="ID користувача (порожнє для системних подій)")
    user_email: str | None = Field(
        None, description="Email користувача-ініціатора для зручності аудиту"
    )
    action: AuditAction = Field(..., description="Тип зафіксованої події")
    entity_type: EntityType = Field(..., description="Тип сутності, над якою виконано дію")
    entity_id: UUID = Field(..., description="ID сутності, над якою виконано дію")
    details: str | None = Field(None, description="Причина або додаткові деталі без ПДн")
    timestamp: datetime = Field(..., description="Часова мітка події в UTC")


# Використання ШІ: схему підготовлено за допомогою ШІ Gemini на основі
# models.AuditLog і data-model.md;
# перевірено та затверджено учасником команди.
