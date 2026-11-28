"""Vista previa editable antes de mandar y la propuesta en Word para retocarla."""

from io import BytesIO

import docx
from sqlalchemy import text

from app.core.db import DbContext, session_scope
from app.core.enums import Role
from tests.proposals.test_pdf import _text
from tests.proposals.test_proposals import _send
from tests.security.harness import build_org, logged_in


def _proposals(org_id: object) -> int:
    with session_scope(DbContext(organization_id=org_id)) as s:  # type: ignore[arg-type]
        return int(s.execute(text("SELECT count(*) FROM proposals")).scalar_one())


def test_preview_shows_the_edited_texts_and_saves_nothing() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    before = _proposals(world.organization_id)
    response = owner.post(
        f"/api/v1/budgets/{world.ids['budget_id']}/proposals/preview",
        json={
            "title": "Lanzamiento de temporada",
            "intro": "Gracias por pensar en nosotros para este evento.",
            "payment_terms": "50 % al confirmar",
        },
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    content = _text(response.content)
    for piece in (
        "VISTA PREVIA",
        "Lanzamiento de temporada",
        "Gracias por pensar en nosotros",
        "50 % al confirmar",
        "Hecho con Handie",
    ):
        assert piece in content
    for internal in ("1.000,00", "Proveedor ejemplo"):
        assert internal not in content
    assert _proposals(world.organization_id) == before

    # Quien no puede mandar propuestas tampoco arma la vista previa.
    viewer = logged_in(world.members[Role.VIEWER])
    denied = viewer.post(f"/api/v1/budgets/{world.ids['budget_id']}/proposals/preview", json={})
    assert denied.status_code == 403


def test_the_sent_proposal_downloads_as_an_editable_word() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    created = _send(
        owner,
        world,
        display_mode="DETAILED",
        title="Lanzamiento de temporada",
        intro="Gracias por pensar en nosotros.",
        payment_terms="50 % al confirmar",
    )
    proposal = created["proposal"]
    viewer = logged_in(world.members[Role.VIEWER])
    response = viewer.get(f"/api/v1/proposals/{proposal['id']}/docx")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert f"propuesta-{proposal['number']}.docx" in response.headers["content-disposition"]

    document = docx.Document(BytesIO(response.content))
    body = "\n".join(p.text for p in document.paragraphs)
    cells = "\n".join(c.text for t in document.tables for r in t.rows for c in r.cells)
    footer = "\n".join(p.text for s in document.sections for p in s.footer.paragraphs)
    everything = f"{body}\n{cells}"
    for piece in (
        f"PROPUESTA Nº {proposal['number']}",
        "Lanzamiento de temporada",
        "Gracias por pensar en nosotros.",
        "Cliente ejemplo",
        "$ 1.694,00",
        "50 % al confirmar",
    ):
        assert piece in everything
    assert "Hecho con Handie" in footer
    for internal in ("1.000,00", "Proveedor ejemplo", "40 %"):
        assert internal not in everything

    # Otra organización no la ve.
    other = build_org("b")
    stranger = logged_in(other.members[Role.OWNER])
    assert stranger.get(f"/api/v1/proposals/{proposal['id']}/docx").status_code == 404
