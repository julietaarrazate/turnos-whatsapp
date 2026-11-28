"""Plantilla de documentos de la productora: logo, color, contacto y textos por defecto."""

import base64

from app.core.enums import Role
from app.modules.proposals.pdf import render_html
from app.modules.proposals.public_schemas import PublicSnapshot
from tests.conftest import make_client
from tests.proposals.test_proposals import _ok, _send
from tests.security.harness import build_org, logged_in

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
LOGO = "data:image/png;base64," + base64.b64encode(PNG).decode()


def test_owner_sets_the_template_and_proposals_carry_it() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    assert _ok(owner.get("/api/v1/organization/branding"))["color"] == "#2b2fa8"

    saved = _ok(
        owner.put(
            "/api/v1/organization/branding",
            json={
                "logo": LOGO,
                "color": "#C2338E",
                "email": " hola@productora.example.com ",
                "phone": "11 5555-0000",
                "terms": "Precios en pesos.",
                "payment_terms": "50 % al confirmar",
                "valid_days": 10,
                "footer": "Productora SA · Av. Siempre Viva 123",
            },
        )
    )
    assert saved["color"] == "#c2338e"
    assert saved["email"] == "hola@productora.example.com"

    created = _send(owner, world)
    token = str(created["public_path"]).removeprefix("/p/")
    snapshot = _ok(make_client().get(f"/api/v1/public/proposals/{token}"))["proposal"]
    assert snapshot["branding"]["logo"] == LOGO
    html = render_html(PublicSnapshot.model_validate(snapshot))
    assert LOGO in html
    assert "#c2338e" in html
    assert "Productora SA · Av. Siempre Viva 123" in html
    assert "Hecho con Handie" in html

    logs = _ok(owner.get("/api/v1/audit-logs"))["items"]
    changed = next(e for e in logs if e["action"] == "org.documents_changed")
    assert changed["after"]["logo"] is True  # el logo en sí no va a la auditoría


def test_bad_logos_and_colors_are_rejected_and_only_admins_edit() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    fake = "data:image/png;base64," + base64.b64encode(b"<svg onload=alert(1)>").decode()
    for body in ({"logo": fake}, {"logo": "https://x.example.com/logo.png"}, {"color": "red"}):
        assert owner.put("/api/v1/organization/branding", json=body).status_code == 422
    big = "data:image/png;base64," + base64.b64encode(PNG + b"\x00" * 210_000).decode()
    assert owner.put("/api/v1/organization/branding", json={"logo": big}).status_code == 422

    quoter = logged_in(world.members[Role.QUOTER])
    assert quoter.get("/api/v1/organization/branding").status_code == 200
    assert quoter.put("/api/v1/organization/branding", json={}).status_code == 403
