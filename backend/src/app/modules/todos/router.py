from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.core.db import DbSession
from app.core.permissions import Permission
from app.modules.auth import TenantContext, require
from app.modules.todos import service
from app.modules.todos.schemas import TodoIn, TodoItem, TodoUpdate

router = APIRouter(prefix="/api/v1", tags=["todos"])

OwnWork = Annotated[TenantContext, Depends(require(Permission.WORK_OWN))]


@router.get("/todos")
def list_todos(ctx: OwnWork, db: DbSession) -> list[TodoItem]:
    """Mis pendientes sueltos (los que anoté y los que me asignaron)."""
    return service.list_todos(db, ctx)


@router.post("/todos", status_code=status.HTTP_201_CREATED)
def create_todo(body: TodoIn, ctx: OwnWork, db: DbSession) -> TodoItem:
    return service.create_todo(db, ctx, body)


@router.patch("/todos/{todo_id}")
def update_todo(todo_id: UUID, body: TodoUpdate, ctx: OwnWork, db: DbSession) -> TodoItem:
    """Cambiar texto, prioridad, fecha o responsable, o tildarlo (done)."""
    return service.update_todo(db, ctx, todo_id, body)


@router.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_todo(todo_id: UUID, ctx: OwnWork, db: DbSession) -> None:
    service.delete_todo(db, ctx, todo_id)
