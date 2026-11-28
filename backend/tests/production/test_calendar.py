"""Calendario: eventos con armado y desarme, tareas y piezas con fecha, sin plata."""

from datetime import timedelta

from app.core.enums import Role
from app.modules.catalog import today_ar
from tests.production.test_production import _approved
from tests.proposals.test_proposals import _ok
from tests.security.harness import build_org, logged_in


def test_calendar_shows_setup_event_teardown_tasks_and_pieces() -> None:
    world = build_org("a")
    owner = _approved(world)
    event_id = str(world.ids["event_id"])
    today = today_ar()
    start = today + timedelta(days=10)
    _ok(
        owner.patch(
            f"/api/v1/events/{event_id}",
            json={
                "start_date": start.isoformat(),
                "end_date": (start + timedelta(days=1)).isoformat(),
                "setup_days": 2,
                "teardown_days": 1,
            },
        )
    )
    _ok(owner.post(f"/api/v1/events/{event_id}/start-production"))
    due = (today + timedelta(days=5)).isoformat()
    _ok(
        owner.post(
            f"/api/v1/events/{event_id}/tasks", json={"title": "Pedir planos", "due_date": due}
        ),
        201,
    )
    piece = _ok(
        owner.post(f"/api/v1/events/{event_id}/pieces", json={"name": "Tarima", "due_date": due}),
        201,
    )

    window = {"start": today.isoformat(), "end": (today + timedelta(days=30)).isoformat()}
    data = _ok(owner.get("/api/v1/calendar", params=window))
    [event] = [e for e in data["events"] if e["id"] == event_id]
    assert event["setup_from"] == (start - timedelta(days=2)).isoformat()
    assert event["end_date"] == (start + timedelta(days=1)).isoformat()
    assert event["teardown_to"] == (start + timedelta(days=2)).isoformat()
    assert "Pedir planos" in [t["title"] for t in data["tasks"]]
    assert piece["id"] in [p["id"] for p in data["pieces"]]
    assert "total" not in str(data)
    assert "margin" not in str(data)

    # Un rango que solo toca el desarme igual trae el evento.
    teardown_day = (start + timedelta(days=2)).isoformat()
    only_teardown = _ok(
        owner.get("/api/v1/calendar", params={"start": teardown_day, "end": teardown_day})
    )
    assert [e["id"] for e in only_teardown["events"]] == [event_id]

    # Hecho o montado ya no aparece.
    _ok(owner.patch(f"/api/v1/pieces/{piece['id']}", json={"status": "MOUNTED"}))
    data = _ok(owner.get("/api/v1/calendar", params=window))
    assert piece["id"] not in [p["id"] for p in data["pieces"]]


def test_calendar_rejects_huge_ranges_and_crew_does_not_see_it() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    today = today_ar()
    huge = owner.get(
        "/api/v1/calendar",
        params={"start": today.isoformat(), "end": (today + timedelta(days=400)).isoformat()},
    )
    assert (huge.status_code, huge.json()["code"]) == (422, "invalid_range")
    crew = logged_in(world.members[Role.CREW])
    window = {"start": today.isoformat(), "end": today.isoformat()}
    assert crew.get("/api/v1/calendar", params=window).status_code == 403
