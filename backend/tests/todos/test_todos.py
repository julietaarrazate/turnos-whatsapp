"""Pendientes: anotar en un renglón, tildar, prioridad y fecha; cada quien ve lo suyo."""

from datetime import timedelta
from typing import Any

from app.core.enums import Role
from app.modules.catalog import today_ar
from tests.security.harness import build_org, logged_in


def _titles(items: list[dict[str, Any]]) -> list[str]:
    return [i["title"] for i in items]


def test_write_check_and_order_by_late_then_priority() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    today = today_ar()
    for body in (
        {"title": "Normal sin fecha"},
        {"title": "Urgente mañana", "priority": "URGENT", "due_date": str(today + timedelta(1))},
        {"title": "Atrasada", "due_date": str(today - timedelta(2))},
        {"title": "Importante hoy", "priority": "HIGH", "due_date": str(today)},
    ):
        response = owner.post("/api/v1/todos", json=body)
        assert response.status_code == 201, response.text
    items = owner.get("/api/v1/todos").json()
    expected = ["Atrasada", "Urgente mañana", "Importante hoy", "Normal sin fecha"]
    assert _titles(items)[:4] == expected
    late = next(i for i in items if i["title"] == "Atrasada")
    assert late["late"] is True
    assert late["assignee_name"] == late["created_by_name"]

    # Tildada: baja al final y deja de estar atrasada; se puede destildar.
    done = owner.patch(f"/api/v1/todos/{late['id']}", json={"done": True}).json()
    assert done["done_at"] is not None
    assert done["late"] is False
    assert owner.get("/api/v1/todos").json()[-1]["title"] == "Atrasada"
    undone = owner.patch(f"/api/v1/todos/{late['id']}", json={"done": False}).json()
    assert undone["done_at"] is None


def test_assign_to_a_teammate_with_an_event_and_who_sees_it() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    manager = world.members[Role.MANAGER]
    created = owner.post(
        "/api/v1/todos",
        json={
            "title": "Pedir la OC",
            "assignee_user_id": str(manager.user_id),
            "event_id": str(world.ids["event_id"]),
        },
    )
    assert created.status_code == 201, created.text
    todo = created.json()
    assert todo["event"]["id"] == str(world.ids["event_id"])

    manager_client = logged_in(manager)
    assert "Pedir la OC" in _titles(manager_client.get("/api/v1/todos").json())
    # Quien la recibe la puede tildar, pero no borrar (la anotó otra persona).
    checked = manager_client.patch(f"/api/v1/todos/{todo['id']}", json={"done": True})
    assert checked.status_code == 200
    assert manager_client.delete(f"/api/v1/todos/{todo['id']}").status_code == 403

    # Otra persona del equipo no la ve; para ella no existe.
    viewer = logged_in(world.members[Role.VIEWER])
    assert "Pedir la OC" not in _titles(viewer.get("/api/v1/todos").json())
    assert viewer.patch(f"/api/v1/todos/{todo['id']}", json={"done": False}).status_code == 404

    # Ni alguien de otra organización.
    other = build_org("b")
    stranger = logged_in(other.members[Role.OWNER])
    assert stranger.patch(f"/api/v1/todos/{todo['id']}", json={"done": False}).status_code == 404
    # Ni se puede asignar a alguien de afuera, ni colgar de un evento ajeno.
    outsider = stranger.post(
        "/api/v1/todos", json={"title": "x", "assignee_user_id": str(manager.user_id)}
    )
    assert (outsider.status_code, outsider.json()["code"]) == (422, "assignee_not_member")
    foreign_event = stranger.post(
        "/api/v1/todos", json={"title": "x", "event_id": str(world.ids["event_id"])}
    )
    assert (foreign_event.status_code, foreign_event.json()["code"]) == (422, "event_not_found")

    assert owner.delete(f"/api/v1/todos/{todo['id']}").status_code == 204
    assert "Pedir la OC" not in _titles(manager_client.get("/api/v1/todos").json())


def test_the_workshop_writes_its_own_but_cannot_assign_to_others() -> None:
    world = build_org("a")
    crew = logged_in(world.members[Role.CREW])
    assert crew.post("/api/v1/todos", json={"title": "Comprar tornillos"}).status_code == 201
    other = crew.post(
        "/api/v1/todos",
        json={"title": "x", "assignee_user_id": str(world.members[Role.OWNER].user_id)},
    )
    assert other.status_code == 403
