from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class Person(BaseModel):
    user_id: UUID
    name: str


class PhotoIn(BaseModel):
    """La foto en base64, ya achicada en el teléfono (JPG, PNG, WEBP o HEIC; ≤ 10 MB)."""

    filename: str = Field(min_length=1, max_length=255)
    file_base64: str = Field(min_length=4, max_length=14_000_000)


class AudioIn(BaseModel):
    """Una nota de voz grabada en el teléfono (WebM, Ogg o MP4), ≤ 1 minuto (2 MB)."""

    filename: str = Field(min_length=1, max_length=255)
    file_base64: str = Field(min_length=4, max_length=2_800_000)


class MessageIn(BaseModel):
    event_id: UUID | None = None  # vacío = chat general
    body: str = Field(default="", max_length=4000)  # puede ir vacío si hay foto o audio
    mentions: list[UUID] = Field(default_factory=list, max_length=20)
    photo: PhotoIn | None = None
    audio: AudioIn | None = None


class MessageOut(BaseModel):
    id: UUID
    event_id: UUID | None
    author_user_id: UUID
    author_name: str
    body: str | None  # None si se borró
    mentions: list[Person]
    has_photo: bool
    has_audio: bool
    created_at: datetime
    mine: bool
    can_delete: bool


class MessagePage(BaseModel):
    items: list[MessageOut]  # del más viejo al más nuevo
    has_more: bool


class LastMessage(BaseModel):
    author_name: str
    body: str | None
    created_at: datetime


class ChannelOut(BaseModel):
    event_id: UUID | None
    number: int | None
    name: str  # "Equipo" para el general
    unread: int
    mentioned: bool  # hay una mención sin leer
    last: LastMessage | None


class ChannelsOut(BaseModel):
    channels: list[ChannelOut]
    unread: int


class ReadIn(BaseModel):
    event_id: UUID | None = None
