"""Documentos en PDF con la plantilla de la productora: orden de compra, hoja de ruta (sin
costos), constancia de cobro, resumen de cuenta y detalle para facturar."""

from typing import Any

from app.core.enums import Role
from app.modules.catalog import today_ar
from tests.production.test_production import _approved, _production
from tests.proposals.test_pdf import _text
from tests.proposals.test_proposals import _ok
from tests.security.harness import build_org, logged_in


def _pdf(response: Any) -> str:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    return _text(response.content)


def test_purchase_order_and_run_sheet_pdfs() -> None:
    world = build_org("a")
    owner = _approved(world)
    event_id = world.ids["event_id"]
    _ok(owner.put("/api/v1/organization/branding", json={"phone": "11 5555-0000"}))
    _ok(owner.post(f"/api/v1/events/{event_id}/start-production"))
    hire = next(s for s in _production(owner, world)["suppliers"] if s["supplier_id"])
    order = _ok(owner.post(f"/api/v1/event-suppliers/{hire['id']}/purchase-orders", json={}), 201)

    text = _pdf(owner.get(f"/api/v1/purchase-orders/{order['id']}/pdf"))
    assert f"ORDEN DE COMPRA Nº {order['number']}" in text
    assert hire["supplier_name"] in text
    assert "11 5555-0000" in text
    assert "Hecho con Handie" in text

    # La hoja de ruta va al equipo: sin costos, aunque quien la baja los vea.
    sheet = _pdf(owner.get(f"/api/v1/events/{event_id}/run-sheet/pdf"))
    assert "HOJA DE RUTA" in sheet
    assert hire["supplier_name"] in sheet
    assert "$" not in sheet
    viewer = logged_in(world.members[Role.VIEWER])
    assert viewer.get(f"/api/v1/purchase-orders/{order['id']}/pdf").status_code == 403


def test_receipt_statement_and_billing_detail() -> None:
    from tests.proposals.test_decisions import _decide  # noqa: PLC0415
    from tests.proposals.test_proposals import _send  # noqa: PLC0415

    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    created = _send(owner, world)
    _ok(_decide(created, "accept", name="Ana", email="ana@x.com"))
    event_id = world.ids["event_id"]
    today = today_ar().isoformat()
    paid = _ok(
        owner.post(
            f"/api/v1/events/{event_id}/payments",
            json={
                "direction": "IN",
                "kind": "DEPOSIT",
                "amount": "500.00",
                "paid_on": today,
                "method": "TRANSFER",
            },
        ),
        201,
    )
    _ok(
        owner.post(
            f"/api/v1/events/{event_id}/payments",
            json={"direction": "IN", "kind": "BALANCE", "amount": "700.00", "due_date": today},
        ),
        201,
    )
    payments = paid["client"]["payments"]
    receipt_id = next(p["id"] for p in payments if p["paid_on"])

    receipt = _pdf(owner.get(f"/api/v1/payments/{receipt_id}/receipt"))
    assert "CONSTANCIA DE COBRO" in receipt
    assert "$ 500,00" in receipt
    assert "no es una factura" in receipt

    statement = _pdf(owner.get(f"/api/v1/events/{event_id}/statement"))
    assert "RESUMEN DE CUENTA" in statement
    assert "$ 700,00" in statement

    billing = _pdf(owner.get(f"/api/v1/events/{event_id}/billing-detail"))
    assert "DETALLE PARA FACTURAR" in billing
    assert "Ya se cobraron $ 500,00" in billing

    production = logged_in(world.members[Role.PRODUCTION])  # sin márgenes
    for path in (
        f"/payments/{receipt_id}/receipt",
        f"/events/{event_id}/statement",
        f"/events/{event_id}/billing-detail",
    ):
        assert production.get(f"/api/v1{path}").status_code == 403


def test_billing_detail_needs_an_accepted_proposal() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    response = owner.get(f"/api/v1/events/{world.ids['event_id']}/billing-detail")
    assert (response.status_code, response.json()["code"]) == (409, "no_accepted_proposal")
