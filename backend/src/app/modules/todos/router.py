from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.core.db import DbSession
from app.core.jobs import drain, enqueue
from app.core.permissions import Permission
from app.core.rate_limit import enforce
from app.modules.auth import Public, TenantContext, require
from app.modules.todos import reminders, service
from app.modules.todos.schemas import TodoIn, TodoItem, TodoUpdate

router = APIRouter(prefix="/api/v1", tags=["todos"])

OwnWork = Annotated[TenantContext, Depends(require(Permission.WORK_OWN))]


@router.get("/todos")
def list_todos(ctx: OwnWork, db: DbSession) -> list[TodoItem]:
    """Mis pendientes sueltos (los que anoté y los que me asignaron)."""
    return service.list_todos(db, ctx)


def _tell_assignee(db: DbSession, ctx: TenantContext, todo: TodoItem) -> None:
    """Aviso a quien se lo pasaron (cola en la base: sale después de guardar)."""
    if todo.assignee_user_id != ctx.user_id and todo.done_at is None:
        payload = {"organization_id": str(ctx.organization_id), "todo_id": str(todo.id)}
        enqueue(db, "todo.assigned", payload)


@router.post("/todos", status_code=status.HTTP_201_CREATED)
def create_todo(body: TodoIn, ctx: OwnWork, db: DbSession) -> TodoItem:
    """Anotar un pendiente. Si es para otra persona, le llega un aviso al teléfono."""
    todo = service.create_todo(db, ctx, body)
    _tell_assignee(db, ctx, todo)
    return todo


@router.patch("/todos/{todo_id}")
def update_todo(todo_id: UUID, body: TodoUpdate, ctx: OwnWork, db: DbSession) -> TodoItem:
    """Cambiar texto, prioridad, fecha o responsable, o tildarlo (done)."""
    todo = service.update_todo(db, ctx, todo_id, body)
    if "assignee_user_id" in body.model_fields_set:
        _tell_assignee(db, ctx, todo)
    return todo


@router.delete("/todos/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_todo(todo_id: UUID, ctx: OwnWork, db: DbSession) -> None:
    service.delete_todo(db, ctx, todo_id)


@router.post(
    "/reminders/run",
    dependencies=[Public],
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def run_reminders() -> Response:
    """Resumen de la mañana (lo llama GitHub Actions a diario). Sin clave a propósito: no
    devuelve nada y cada persona recibe a lo sumo uno por día."""
    enforce("reminders:run", limit=12, window_seconds=3600)
    reminders.run_daily()
    drain()  # de paso, lo que haya quedado en la cola (servidor dormido o reiniciado)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
