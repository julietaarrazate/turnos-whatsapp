"""Chat interno: por evento y general, menciones con aviso, sin leer y quién ve qué."""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import update

from app.core.db import DbContext, session_scope
from app.core.enums import Role
from app.modules.chat import ChatMessage
from app.modules.push import service as push
from tests.security.harness import build_org, logged_in

KEYS = {"p256dh": "B" + "x" * 86, "auth": "y" * 22}


def _channel(client: Any, event_id: Any) -> dict[str, Any]:
    data = client.get("/api/v1/chat/channels").json()
    key = str(event_id) if event_id else None
    return next(c for c in data["channels"] if c["event_id"] == key)


def test_talk_in_an_event_and_unread_counts() -> None:
    world = build_org("a")
    event_id = world.ids["event_id"]
    owner = logged_in(world.members[Role.OWNER])
    manager = logged_in(world.members[Role.MANAGER])

    sent = owner.post(
        "/api/v1/chat/messages", json={"event_id": str(event_id), "body": " ¿Llegó el sonido? "}
    )
    assert sent.status_code == 201, sent.text
    assert sent.json()["body"] == "¿Llegó el sonido?"
    assert sent.json()["mine"] is True

    page = manager.get("/api/v1/chat/messages", params={"event_id": str(event_id)}).json()
    assert [m["body"] for m in page["items"]][-1] == "¿Llegó el sonido?"
    assert page["items"][-1]["mine"] is False
    # El harness ya dejó un mensaje del dueño: el gerente tiene 2 sin leer; quien escribe, 0.
    assert _channel(manager, event_id)["unread"] == 2
    assert _channel(owner, event_id)["unread"] == 0
    assert manager.post("/api/v1/chat/read", json={"event_id": str(event_id)}).status_code == 204
    assert _channel(manager, event_id)["unread"] == 0
    assert manager.get("/api/v1/chat/channels").json()["unread"] == 0

    # El chat general está siempre primero para la oficina.
    general = owner.post("/api/v1/chat/messages", json={"body": "Mañana reunión 10 h"})
    assert general.status_code == 201
    channels = manager.get("/api/v1/chat/channels").json()["channels"]
    assert channels[0]["event_id"] is None
    assert channels[0]["name"] == "Equipo"
    assert channels[0]["unread"] == 1
    assert channels[0]["last"]["body"] == "Mañana reunión 10 h"


def test_older_pages_and_deleting_within_five_minutes() -> None:
    world = build_org("a")
    owner = logged_in(world.members[Role.OWNER])
    for i in range(55):
        owner.post("/api/v1/chat/messages", json={"body": f"m{i}"})
    first = owner.get("/api/v1/chat/messages").json()
    assert first["has_more"] is True
    assert len(first["items"]) == 50
    assert first["items"][-1]["body"] == "m54"
    older = owner.get("/api/v1/chat/messages", params={"before": first["items"][0]["id"]}).json()
    assert [m["body"] for m in older["items"]] == [f"m{i}" for i in range(5)]
    assert older["has_more"] is False

    last = first["items"][-1]
    assert last["can_delete"] is True
    manager = logged_in(world.members[Role.MANAGER])
    assert manager.delete(f"/api/v1/chat/messages/{last['id']}").status_code == 403
    assert owner.delete(f"/api/v1/chat/messages/{last['id']}").status_code == 204
    gone = owner.get("/api/v1/chat/messages").json()["items"][-1]
    assert gone["body"] is None
    assert gone["can_delete"] is False

    # Pasados 5 minutos, queda.
    old = first["items"][-2]
    with session_scope(DbContext(organization_id=world.organization_id)) as s:
        s.execute(
            update(ChatMessage)
            .where(ChatMessage.id == old["id"])
            .values(created_at=ChatMessage.created_at - timedelta(minutes=6))
        )
    late = owner.delete(f"/api/v1/chat/messages/{old['id']}")
    assert (late.status_code, late.json()["code"]) == (409, "too_late")


def test_the_workshop_only_sees_events_where_it_has_work() -> None:
    world = build_org("a")
    event_id = world.ids["event_id"]
    owner = logged_in(world.members[Role.OWNER])
    crew = logged_in(world.members[Role.CREW])

    # Sin nada asignado: ni el general ni el evento existen para el taller.
    assert crew.get("/api/v1/chat/channels").json()["channels"] == []
    assert crew.get("/api/v1/chat/messages").status_code == 404
    assert crew.get("/api/v1/chat/messages", params={"event_id": str(event_id)}).status_code == 404
    assert crew.post("/api/v1/chat/messages", json={"body": "hola"}).status_code == 404
    # No se lo puede mencionar en un evento que no ve.
    people = owner.get("/api/v1/chat/people", params={"event_id": str(event_id)}).json()
    crew_id = str(world.members[Role.CREW].user_id)
    assert crew_id not in {p["user_id"] for p in people}

    # Con una pieza asignada, ese evento aparece y puede charlar ahí.
    piece = owner.patch(
        f"/api/v1/pieces/{world.ids['piece_id']}", json={"assignee_user_id": crew_id}
    )
    assert piece.status_code == 200, piece.text
    channels = crew.get("/api/v1/chat/channels").json()["channels"]
    assert [c["event_id"] for c in channels] == [str(event_id)]
    ok = crew.post(
        "/api/v1/chat/messages", json={"event_id": str(event_id), "body": "Arranco el mostrador"}
    )
    assert ok.status_code == 201
    assert crew_id in {
        p["user_id"]
        for p in owner.get("/api/v1/chat/people", params={"event_id": str(event_id)}).json()
    }

    # Otra organización no ve nada.
    other = build_org("b")
    stranger = logged_in(other.members[Role.OWNER])
    assert (
        stranger.get("/api/v1/chat/messages", params={"event_id": str(event_id)}).status_code == 404
    )
    assert stranger.delete(f"/api/v1/chat/messages/{world.ids['message_id']}").status_code == 404


def test_mentions_ping_only_who_was_mentioned_and_can_see(monkeypatch: pytest.MonkeyPatch) -> None:
    world = build_org("a")
    event_id = world.ids["event_id"]
    owner = logged_in(world.members[Role.OWNER])
    manager = logged_in(world.members[Role.MANAGER])
    viewer = logged_in(world.members[Role.VIEWER])
    devices = {}
    for name, client in (("manager", manager), ("viewer", viewer), ("owner", owner)):
        endpoint = f"https://fcm.googleapis.com/fcm/send/chat-{name}-{id(client)}"
        client.post("/api/v1/push/subscriptions", json={"endpoint": endpoint, "keys": KEYS})
        devices[name] = endpoint
    sent: dict[str, list[push.Message]] = {}
    monkeypatch.setattr(
        push, "_send", lambda sub, msg, _pem: sent.setdefault(sub.endpoint, []).append(msg) or True
    )
    crew_id = world.members[Role.CREW].user_id  # no ve este evento: no se lo menciona
    message = owner.post(
        "/api/v1/chat/messages",
        json={
            "event_id": str(event_id),
            "body": "@Gerente ¿confirmaste el sonido?",
            "mentions": [str(world.members[Role.MANAGER].user_id), str(crew_id)],
        },
    ).json()
    assert [p["user_id"] for p in message["mentions"]] == [str(world.members[Role.MANAGER].user_id)]
    [notice] = sent[devices["manager"]]
    assert "te mencionó" in notice.title
    assert notice.body == "@Gerente ¿confirmaste el sonido?"
    assert notice.url == f"/chat?canal={event_id}"
    assert devices["viewer"] not in sent
    assert devices["owner"] not in sent
    assert _channel(manager, event_id)["mentioned"] is True


def test_photo_and_voice_note_only_for_who_sees_the_chat() -> None:
    from tests.production.test_piece_updates import JPEG, WEBM, _audio, _photo  # noqa: PLC0415

    world = build_org("a")
    event_id = str(world.ids["event_id"])
    owner = logged_in(world.members[Role.OWNER])
    sent = owner.post(
        "/api/v1/chat/messages", json={"event_id": event_id, "photo": _photo(), "audio": _audio()}
    )
    assert sent.status_code == 201, sent.text
    message = sent.json()
    assert message["body"] == ""
    assert (message["has_photo"], message["has_audio"]) == (True, True)
    assert _channel(owner, event_id)["last"]["body"] == "📷 Foto"

    manager = logged_in(world.members[Role.MANAGER])
    photo = manager.get(f"/api/v1/chat/messages/{message['id']}/photo")
    assert photo.status_code == 200
    assert photo.content == JPEG
    audio = manager.get(f"/api/v1/chat/messages/{message['id']}/audio")
    assert audio.headers["content-type"] == "audio/webm"
    assert audio.content == WEBM

    # El taller sin nada asignado en ese evento no la ve; otra organización tampoco.
    crew = logged_in(world.members[Role.CREW])
    assert crew.get(f"/api/v1/chat/messages/{message['id']}/photo").status_code == 404
    stranger = logged_in(build_org("b").members[Role.OWNER])
    assert stranger.get(f"/api/v1/chat/messages/{message['id']}/photo").status_code == 404
    # Un mensaje sin nada no se manda; una foto que no es foto, tampoco.
    empty = owner.post("/api/v1/chat/messages", json={"event_id": event_id, "body": "  "})
    assert (empty.status_code, empty.json()["code"]) == (422, "empty_message")
    fake = owner.post(
        "/api/v1/chat/messages", json={"body": "x", "photo": _photo(WEBM, "foto.jpg")}
    )
    assert fake.status_code == 415
    # Borrado: ya no se ve ni la foto.
    assert owner.delete(f"/api/v1/chat/messages/{message['id']}").status_code == 204
    assert manager.get(f"/api/v1/chat/messages/{message['id']}/photo").status_code == 404
