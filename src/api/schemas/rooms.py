"""Схеми для приміщень і запитів на модерацію (FR-003, FR-011, US-001)."""

from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BuildingEnum(str, Enum):
    CORP_1 = "Корпус 1"
    CORP_2 = "Корпус 2"
    CORP_3 = "Корпус 3"
    CORP_4 = "Корпус 4"
    CORP_5 = "Корпус 5"
    CORP_6 = "Корпус 6"
    CORP_7 = "Корпус 7"
    CORP_8 = "Корпус 8"
    CORP_9 = "Корпус 9"
    CORP_10 = "Корпус 10"
    CORP_KMC = "КМЦ"
    CORP_LIBRARY = "Наукова бібліотека"
    CORP_MUSEUM = "Історико-музейний комплекс НаУКМА"


class BuildingEnumEn(str, Enum):
    CORP_1 = "Building 1"
    CORP_2 = "Building 2"
    CORP_3 = "Building 3"
    CORP_4 = "Building 4"
    CORP_5 = "Building 5"
    CORP_6 = "Building 6"
    CORP_7 = "Building 7"
    CORP_8 = "Building 8"
    CORP_9 = "Building 9"
    CORP_10 = "Building 10"
    CORP_KMC = "Cultural and Art Center (KMC)"
    CORP_LIBRARY = "Research Library"
    CORP_MUSEUM = "Historical and Museum Complex of NaUKMA"


class ModerationStatusEnum(str, Enum):
    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"


class RoomCreate(BaseModel):
    """Запит постачальника на додавання нового приміщення (FR-011)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name_ua: str = Field(..., min_length=2, max_length=120, examples=["Аудиторія 4-305"])
    name_en: str | None = Field(
        None,
        min_length=2,
        max_length=120,
        description="Назва англійською (за відсутності формується автоматично)",
        examples=["Room 4-305"],
    )
    building_ua: BuildingEnum = Field(..., description="Корпус")
    room_number: str = Field(..., min_length=1, max_length=20, examples=["305"])
    capacity: int = Field(..., ge=1, le=500, examples=[30])
    has_projector: bool = Field(False, description="Наявність проєктора")
    is_shelter: bool = Field(False, description="Чи є укриттям")


class RoomUpdate(BaseModel):
    """Запит постачальника на редагування власного приміщення з повторною модерацією (FR-011)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name_ua: str | None = Field(None, min_length=2, max_length=120, examples=["Аудиторія 4-305"])
    name_en: str | None = Field(None, min_length=2, max_length=120, examples=["Room 4-305"])
    building_ua: BuildingEnum | None = Field(None, description="Корпус")
    room_number: str | None = Field(None, min_length=1, max_length=20, examples=["305"])
    capacity: int | None = Field(None, ge=1, le=500, examples=[35])
    has_projector: bool | None = Field(None, description="Наявність проєктора")
    is_shelter: bool | None = Field(None, description="Чи є укриттям")

    @model_validator(mode="after")
    def _require_at_least_one_field(self) -> "RoomUpdate":
        provided = [
            getattr(self, field_name)
            for field_name in self.model_fields_set
            if getattr(self, field_name) is not None
        ]
        if not provided:
            raise ValueError("Передайте хоча б одне поле для редагування приміщення")
        return self


class RoomModerationIn(BaseModel):
    """Рішення адміністратора щодо запиту на публікацію приміщення (FR-011, D-03)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    moderation_status: Literal[
        ModerationStatusEnum.APPROVED,
        ModerationStatusEnum.REJECTED,
    ] = Field(..., description="Новий статус модерації: `Approved` або `Rejected`")
    reason: str | None = Field(
        None,
        max_length=500,
        description="Причина рішення (обов'язкова у разі `Rejected`)",
    )

    @model_validator(mode="after")
    def _require_reason_when_rejected(self) -> "RoomModerationIn":
        if self.moderation_status == ModerationStatusEnum.REJECTED and (
            not self.reason or len(self.reason) < 3
        ):
            raise ValueError("При відхиленні приміщення необхідно вказати причину (від 3 символів)")
        return self


class RoomOut(BaseModel):
    """Схема виводу для приміщення."""

    id: UUID = Field(..., description="UUID приміщення")
    provider_id: UUID = Field(..., description="UUID постачальника (відповідального)")
    provider_email: str | None = Field(None, description="Email відповідального постачальника")
    name_ua: str = Field(..., examples=["Аудиторія 1-225"])
    name_en: str = Field(..., examples=["Room 1-225"])
    building_ua: BuildingEnum = Field(..., description="Корпус (українською)")
    building_en: BuildingEnumEn = Field(..., description="Building (English)")
    room_number: str = Field(..., examples=["225"])
    capacity: int = Field(..., ge=1, examples=[40])
    has_projector: bool = Field(..., description="Наявність проєктора")
    is_shelter: bool = Field(..., description="Чи є укриттям")
    moderation_status: ModerationStatusEnum = Field(..., description="Статус модерації")
    approved_by: UUID | None = Field(None, description="UUID адміністратора, який погодив кімнату")
    decision_reason: str | None = Field(None, description="Причина останнього рішення модерації")
    provider_blocked: bool = Field(
        False,
        description=(
            "Постачальника заблоковано: приміщення заморожене — його немає в пошуку й не можна "
            "бронювати, доки адміністратор не призначить іншого постачальника (FR-012)"
        ),
    )


class RoomProviderUpdate(BaseModel):
    """Запит адміністратора на призначення приміщенню іншого постачальника (FR-012)."""

    provider_id: UUID = Field(
        ..., description="UUID нового відповідального: незаблокований користувач із роллю Provider"
    )


# Використання ШІ: При написанні коду було використано допомогу ШІ Gemini.
# Код вичитано, відредаговано та затверджено учасниками команди.
