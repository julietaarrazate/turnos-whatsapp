"""Pagos a proveedores y cobros al cliente: señas, saldos, vencimientos, anulaciones y caja."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

from app.core.enums import Role
from app.modules.catalog import today_ar
from tests.production.test_production import _approved
from tests.proposals.test_proposals import _ok
from tests.security.harness import OrgWorld, build_org, logged_in


def _event_payments(client: Any, world: OrgWorld) -> dict[str, Any]:
    return dict(_ok(client.get(f"/api/v1/events/{world.ids['event_id']}/payments")))


def _pay(client: Any, world: OrgWorld, **body: Any) -> Any:
    return client.post(f"/api/v1/events/{world.ids['event_id']}/payments", json=body)


def test_supplier_deposit_balance_and_client_collections_make_the_cash() -> None:
    world = build_org("a")
    owner = _approved(world)
    supplier_id = str(world.ids["supplier_id"])
    today = today_ar()

    # Seña pagada hoy y saldo programado para dentro de 10 días.
    _ok(
        _pay(
            owner,
            world,
            direction="OUT",
            supplier_id=supplier_id,
            kind="DEPOSIT",
            amount="300.00",
            paid_on=today.isoformat(),
            method="TRANSFER",
        ),
        201,
    )
    data = _ok(
        _pay(
            owner,
            world,
            direction="OUT",
            supplier_id=supplier_id,
            kind="BALANCE",
            amount="700.00",
            due_date=(today + timedelta(days=10)).isoformat(),
        ),
        201,
    )
    [account] = [s for s in data["suppliers"] if s["supplier_id"] == supplier_id]
    assert (account["paid"], account["pending"]) == ("300.00", "700.00")
    assert account["budgeted_cost"] is not None
    # + los 100 programados del evento de ejemplo (sin proveedor).
    assert (data["paid_out"], data["pending_out"]) == ("300.00", "800.00")

    # Cobros: anticipo cobrado y saldo vencido ayer.
    _ok(
        _pay(
            owner,
            world,
            direction="IN",
            kind="DEPOSIT",
            amount="1000.00",
            paid_on=today.isoformat(),
        ),
        201,
    )
    data = _ok(
        _pay(
            owner,
            world,
            direction="IN",
            kind="BALANCE",
            amount="500.00",
            due_date=(today - timedelta(days=1)).isoformat(),
        ),
        201,
    )
    client = data["client"]
    assert (client["collected"], client["pending"]) == ("1000.00", "500.00")
    assert client["sale_net"] is not None
    assert data["cash"] == "700.00"  # 1000 cobrado - 300 pagado
    assert sorted(p["overdue"] for p in client["payments"]) == [False, True]

    # Lo que falta pagar y cobrar, en todos los eventos.
    to_pay = _ok(owner.get("/api/v1/payments/due", params={"direction": "OUT"}))
    assert to_pay["total"] == "800.00"
    to_collect = _ok(owner.get("/api/v1/payments/due", params={"direction": "IN"}))
    assert (to_collect["total"], to_collect["overdue_total"]) == ("500.00", "500.00")
    assert to_collect["items"][0]["counterparty"]


def test_done_payments_are_not_edited_or_deleted_only_voided() -> None:
    world = build_org("a")
    owner = _approved(world)
    today = today_ar().isoformat()
    data = _ok(_pay(owner, world, direction="OUT", amount="100.00", due_date=today), 201)
    pending_id = next(
        p["id"]
        for p in data["suppliers"][-1]["payments"]
        if p["amount"] == "100.00" and p["due_date"] == today
    )

    # Programado: se edita, se marca pagado.
    _ok(owner.patch(f"/api/v1/payments/{pending_id}", json={"amount": "150.00"}))
    paid = _ok(owner.patch(f"/api/v1/payments/{pending_id}", json={"paid_on": today}))
    assert paid["paid_out"] == "150.00"

    # Hecho: no se edita ni se borra; se anula con motivo y deja de sumar.
    edit = owner.patch(f"/api/v1/payments/{pending_id}", json={"amount": "1.00"})
    assert (edit.status_code, edit.json()["code"]) == (409, "payment_done")
    gone = owner.delete(f"/api/v1/payments/{pending_id}")
    assert (gone.status_code, gone.json()["code"]) == (409, "payment_done")
    voided = _ok(owner.post(f"/api/v1/payments/{pending_id}/void", json={"reason": "Duplicado"}))
    assert voided["paid_out"] == "0.00"
    [payment] = [p for p in voided["suppliers"][-1]["payments"] if p["id"] == pending_id]
    assert payment["void_reason"] == "Duplicado"

    # Uno programado sí se borra.
    data = _ok(_pay(owner, world, direction="OUT", amount="50.00", due_date=today), 201)
    new_id = next(p["id"] for p in data["suppliers"][-1]["payments"] if p["amount"] == "50.00")
    _ok(owner.delete(f"/api/v1/payments/{new_id}"))

    actions = [e["action"] for e in _ok(owner.get("/api/v1/audit-logs"))["items"]]
    for action in (
        "payment.created",
        "payment.updated",
        "payment.paid",
        "payment.voided",
        "payment.deleted",
    ):
        assert action in actions


def test_production_pays_suppliers_but_never_sees_client_money() -> None:
    world = build_org("a")
    owner = _approved(world)
    today = today_ar().isoformat()
    _ok(_pay(owner, world, direction="IN", amount="999.00", paid_on=today), 201)
    collection_id = _event_payments(owner, world)["client"]["payments"][0]["id"]

    production = logged_in(world.members[Role.PRODUCTION])
    data = _event_payments(production, world)
    assert data["client"] is None
    assert data["cash"] is None
    assert (data["can_pay"], data["can_collect"]) == (True, False)
    assert "999.00" not in str(data)
    _ok(_pay(production, world, direction="OUT", amount="10.00", due_date=today), 201)
    denied = _pay(production, world, direction="IN", amount="10.00", due_date=today)
    assert denied.status_code == 403
    assert (
        production.patch(f"/api/v1/payments/{collection_id}", json={"description": "x"}).status_code
        == 404
    )
    assert production.get("/api/v1/payments/due", params={"direction": "IN"}).status_code == 403


def test_rules_for_amounts_dates_and_event_state() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    today = today_ar().isoformat()
    early = _pay(owner, world, direction="OUT", amount="10.00", due_date=today)
    assert (early.status_code, early.json()["code"]) == (409, "event_not_approved")

    owner = _approved(world)
    no_date = _pay(owner, world, direction="OUT", amount="10.00")
    assert (no_date.status_code, no_date.json()["code"]) == (422, "due_or_paid")
    supplier_in = _pay(
        owner,
        world,
        direction="IN",
        amount="10.00",
        due_date=today,
        supplier_id=str(world.ids["supplier_id"]),
    )
    assert supplier_in.status_code == 422
    usd = _ok(
        _pay(
            owner,
            world,
            direction="OUT",
            amount="10.00",
            currency="USD",
            fx_rate="1000",
            due_date=today,
        ),
        201,
    )
    # 10 USD a 1000 = 10000 pesos, más los 100 del evento de ejemplo.
    assert Decimal(usd["pending_out"]) == Decimal("10100")
