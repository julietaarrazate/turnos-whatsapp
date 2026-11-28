"""Recordatorios al teléfono: el resumen de la mañana y el aviso cuando te pasan algo."""

from datetime import datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import update

from app.core.db import DbContext, session_scope
from app.core.enums import Role
from app.modules.catalog import today_ar
from app.modules.events import Event
from app.modules.production import MountSoon
from app.modules.push import service as push
from app.modules.todos.reminders import AR, daily_text, run_daily
from tests.security.harness import OrgWorld, build_org, logged_in

KEYS = {"p256dh": "B" + "x" * 86, "auth": "y" * 22}


def _subscribe(client: Any, name: str) -> str:
    endpoint = f"https://fcm.googleapis.com/fcm/send/{name}-{id(client)}"
    response = client.post("/api/v1/push/subscriptions", json={"endpoint": endpoint, "keys": KEYS})
    assert response.status_code == 204
    return endpoint


def _capture(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[push.Message]]:
    sent: dict[str, list[push.Message]] = {}

    def fake(sub: Any, msg: push.Message, _pem: str) -> bool:
        sent.setdefault(sub.endpoint, []).append(msg)
        return True

    monkeypatch.setattr(push, "_send", fake)
    return sent


def _at(hour: int) -> datetime:
    return datetime.now(AR).replace(hour=hour, minute=5)


def test_the_text_says_what_matters() -> None:
    assert daily_text(0, 0, 0, []) is None
    assert daily_text(2, 3, 1, []) == "2 atrasados · 3 para hoy · 1 urgente"
    mount = MountSoon(number=12, name="Stand Expo", days_left=1, open_tasks=4)
    assert daily_text(0, 1, 0, [mount]) == (
        "1 para hoy\nMontaje de #12 Stand Expo mañana: 4 tareas sin hacer"
    )


def _mount_tomorrow_with_open_task(world: OrgWorld) -> None:
    """El evento del harness pasa a producción y monta mañana (su tarea sigue sin hacer)."""
    with session_scope(DbContext(organization_id=world.organization_id)) as s:
        s.execute(
            update(Event)
            .where(Event.id == world.ids["event_id"])
            .values(status="IN_PRODUCTION", start_date=today_ar() + timedelta(days=2), setup_days=1)
        )


def test_morning_summary_once_a_day_only_to_whom_has_something(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    manager = logged_in(world.members[Role.MANAGER])
    viewer = logged_in(world.members[Role.VIEWER])
    today = today_ar()
    owner.post("/api/v1/todos", json={"title": "Atrasado", "due_date": str(today - timedelta(1))})
    owner.post("/api/v1/todos", json={"title": "Urgente", "priority": "URGENT"})
    viewer.post("/api/v1/todos", json={"title": "Algún día"})  # sin fecha ni urgencia
    _mount_tomorrow_with_open_task(world)
    owner_device = _subscribe(owner, "owner")
    manager_device = _subscribe(manager, "manager")
    viewer_device = _subscribe(viewer, "viewer")
    sent = _capture(monkeypatch)

    assert run_daily(_at(7)) == 0  # antes de las 8, nada
    assert sent == {}

    run_daily(_at(9))
    [owner_msg] = sent[owner_device]
    assert owner_msg.title == "Tus pendientes de hoy"
    assert owner_msg.body.startswith("1 atrasado · 1 urgente")
    assert "mañana: 1 tarea sin hacer" in owner_msg.body
    assert owner_msg.url == "/my-work"
    # Quien maneja producción se entera del montaje aunque no tenga nada propio.
    assert "Montaje de #" in sent[manager_device][0].body
    # Quien no tiene nada urgente ni con fecha, y no ve producción, no recibe nada.
    assert viewer_device not in sent

    # Una sola vez por día, aunque lo llamen de nuevo.
    run_daily(_at(10))
    assert len(sent[owner_device]) == 1
    assert len(sent[manager_device]) == 1


def test_the_public_trigger_answers_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    _capture(monkeypatch)
    world = build_org("a")
    response = logged_in(world.members[Role.OWNER]).post("/api/v1/reminders/run")
    assert response.status_code == 204
    assert response.content == b""


def test_whoever_gets_a_todo_assigned_gets_a_notice(monkeypatch: pytest.MonkeyPatch) -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    manager = logged_in(world.members[Role.MANAGER])
    owner_device = _subscribe(owner, "owner")
    manager_device = _subscribe(manager, "manager")
    sent = _capture(monkeypatch)

    created = owner.post(
        "/api/v1/todos",
        json={
            "title": "Pedir la OC",
            "priority": "URGENT",
            "assignee_user_id": str(world.members[Role.MANAGER].user_id),
        },
    )
    assert created.status_code == 201
    [notice] = sent[manager_device]
    assert notice.title.endswith("te pasó un pendiente")
    assert notice.body == "🔴 Pedir la OC"
    # Lo que uno anota para sí no avisa a nadie.
    owner.post("/api/v1/todos", json={"title": "Para mí"})
    assert owner_device not in sent
    assert len(sent[manager_device]) == 1
