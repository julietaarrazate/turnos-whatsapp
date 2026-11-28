"""Órdenes de compra desde la lista de contratación: foto inmutable, numerada, anulable."""

from datetime import timedelta
from typing import Any

from app.core.enums import Role
from app.modules.catalog import today_ar
from tests.production.test_production import _approved, _production
from tests.proposals.test_proposals import _ok
from tests.security.harness import build_org, logged_in


def test_purchase_order_from_hire_list_is_numbered_and_only_cancelled() -> None:
    world = build_org("a")
    owner = _approved(world)
    event_id = world.ids["event_id"]
    start = today_ar() + timedelta(days=7)
    _ok(
        owner.patch(
            f"/api/v1/events/{event_id}",
            json={
                "start_date": start.isoformat(),
                "setup_days": 1,
                "venue": "La Rural",
                "city": "CABA",
            },
        )
    )
    _ok(owner.post(f"/api/v1/events/{event_id}/start-production"))
    hire = next(s for s in _production(owner, world)["suppliers"] if s["supplier_id"])

    first: Any = _ok(
        owner.post(
            f"/api/v1/event-suppliers/{hire['id']}/purchase-orders", json={"notes": "Con flete"}
        ),
        201,
    )
    assert first["supplier_name"] == hire["supplier_name"]
    assert first["total"] == hire["budgeted_cost"]
    assert first["delivery_date"] == (start - timedelta(days=1)).isoformat()
    assert first["delivery_place"] == "La Rural, CABA"
    assert [i["name"] for i in first["items"]] == [i["name"] for i in hire["items"]]
    second: Any = _ok(
        owner.post(
            f"/api/v1/event-suppliers/{hire['id']}/purchase-orders",
            json={"total": "1234.50", "delivery_place": "Depósito"},
        ),
        201,
    )
    assert second["number"] == first["number"] + 1
    assert (second["total"], second["delivery_place"]) == ("1234.50", "Depósito")

    cancelled = _ok(
        owner.post(f"/api/v1/purchase-orders/{first['id']}/cancel", json={"reason": "Error"})
    )
    assert cancelled["cancel_reason"] == "Error"
    again = owner.post(f"/api/v1/purchase-orders/{first['id']}/cancel", json={"reason": "x"})
    assert (again.status_code, again.json()["code"]) == (409, "order_cancelled")
    listed = _ok(owner.get(f"/api/v1/events/{event_id}/purchase-orders"))
    assert [o["number"] for o in listed] == [second["number"], first["number"]]

    actions = [e["action"] for e in _ok(owner.get("/api/v1/audit-logs"))["items"]]
    assert actions.count("purchase_order.created") == 2
    assert "purchase_order.cancelled" in actions


def test_only_who_sees_costs_reads_orders() -> None:
    world = build_org("a")
    owner = _approved(world)
    _ok(owner.post(f"/api/v1/events/{world.ids['event_id']}/start-production"))
    viewer = logged_in(world.members[Role.VIEWER])
    assert viewer.get(f"/api/v1/events/{world.ids['event_id']}/purchase-orders").status_code == 403
    production = logged_in(world.members[Role.PRODUCTION])
    hire = next(s for s in _production(owner, world)["suppliers"] if s["supplier_id"])
    _ok(production.post(f"/api/v1/event-suppliers/{hire['id']}/purchase-orders", json={}), 201)
