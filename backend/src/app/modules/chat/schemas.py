from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class Person(BaseModel):
    user_id: UUID
    name: str


class MessageIn(BaseModel):
    event_id: UUID | None = None  # vacío = chat general
    body: str = Field(min_length=1, max_length=4000)
    mentions: list[UUID] = Field(default_factory=list, max_length=20)


class MessageOut(BaseModel):
    id: UUID
    event_id: UUID | None
    author_user_id: UUID
    author_name: str
    body: str | None  # None si se borró
    mentions: list[Person]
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
