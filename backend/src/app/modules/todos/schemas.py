from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.todos.models import Priority


class TodoIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    priority: Priority = Priority.NORMAL
    due_date: date | None = None
    event_id: UUID | None = None
    # Vacío: para quien lo anota.
    assignee_user_id: UUID | None = None


class TodoUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    priority: Priority | None = None
    due_date: date | None = None
    event_id: UUID | None = None
    assignee_user_id: UUID | None = None
    done: bool | None = None


class TodoEvent(BaseModel):
    id: UUID
    number: int
    name: str


class TodoItem(BaseModel):
    id: UUID
    title: str
    notes: str | None
    priority: Priority
    due_date: date | None
    late: bool
    event: TodoEvent | None
    assignee_user_id: UUID
    assignee_name: str
    created_by: UUID
    created_by_name: str
    done_at: datetime | None
