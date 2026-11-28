"""Liberar espacio de un evento cerrado: se borran del storage fotos, planos y archivos subidos;
los comprobantes quedan. El .zip sigue andando con lo que queda."""

import io
import zipfile
from base64 import b64encode
from typing import Any

from sqlalchemy import update

from app.core.db import DbContext, session_scope
from app.core.enums import Role
from app.modules.events import Event
from tests.production.test_event_files import JPEG, PDF, _add
from tests.proposals.test_proposals import _ok
from tests.security.harness import OrgWorld, build_org, logged_in


def _close(world: OrgWorld) -> None:
    with session_scope(DbContext(organization_id=world.organization_id)) as s:
        s.execute(update(Event).where(Event.id == world.ids["event_id"]).values(status="CLOSED"))


def _storage(client: Any, world: OrgWorld) -> dict[str, Any]:
    return dict(_ok(client.get(f"/api/v1/events/{world.ids['event_id']}/storage")))


def test_release_frees_space_keeps_records_and_the_zip_still_works() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    event_id = world.ids["event_id"]
    file = {"filename": "brief.pdf", "file_base64": b64encode(PDF).decode()}
    added = _ok(_add(owner, world, category="CLIENT", title="Brief", file=file), 201)
    photo = {"filename": "f.jpg", "file_base64": b64encode(JPEG).decode()}
    _ok(owner.post(f"/api/v1/pieces/{world.ids['piece_id']}/updates", json={"photo": photo}), 201)
    used_before = _ok(owner.get("/api/v1/documents/storage"))["used"]

    before = _storage(owner, world)
    assert before["files"] == 2
    assert before["bytes"] == len(PDF) + len(JPEG)
    assert (before["closed"], before["can_release"]) == (False, True)
    early = owner.post(f"/api/v1/events/{event_id}/release-files")
    assert (early.status_code, early.json()["code"]) == (409, "event_not_closed")

    _close(world)
    after = _ok(owner.post(f"/api/v1/events/{event_id}/release-files"))
    assert (after["files"], after["bytes"]) == (0, 0)
    assert (after["released_files"], after["released_bytes"]) == (2, len(PDF) + len(JPEG))
    assert _ok(owner.get("/api/v1/documents/storage"))["used"] == used_before - len(PDF) - len(JPEG)

    # El registro queda; abrir el archivo dice que se liberó.
    file_id = added["id"]
    gone = owner.get(f"/api/v1/event-files/{file_id}/file")
    assert (gone.status_code, gone.json()["code"]) == (410, "file_released")

    # El .zip sigue andando y avisa lo que ya no está.
    response = owner.get(f"/api/v1/events/{event_id}/download")
    bundle = zipfile.ZipFile(io.BytesIO(response.content))
    assert not any(n.startswith("01 Del cliente/") for n in bundle.namelist())
    assert "2 archivo(s) ya se habían liberado" in bundle.read("Léeme.txt").decode()

    # Liberar de nuevo no hace nada; queda en la auditoría.
    assert _ok(owner.post(f"/api/v1/events/{event_id}/release-files"))["released_files"] == 2
    actions = [e["action"] for e in _ok(owner.get("/api/v1/audit-logs"))["items"]]
    assert actions.count("event.files_released") == 1


def test_only_who_closes_events_releases() -> None:
    world = build_org("a")
    _close(world)
    production = logged_in(world.members[Role.PRODUCTION])
    assert _storage(production, world)["can_release"] is False
    denied = production.post(f"/api/v1/events/{world.ids['event_id']}/release-files")
    assert denied.status_code == 403
