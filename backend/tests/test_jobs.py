"""Cola de tareas en la base y límite de intentos compartido entre servidores."""

from typing import Any

import pytest
from sqlalchemy import func, select, update

from app.core import jobs
from app.core.db import session_scope
from app.core.rate_limit import RateLimiter, RateLimitHit
from app.modules.notifications import console_backend
from app.modules.notifications.models import OutboundMessage
from tests.conftest import make_client
from tests.factories import create_member


def _job() -> jobs.Job:
    with session_scope() as db:
        return db.execute(select(jobs.Job).order_by(jobs.Job.id.desc())).scalars().first()  # type: ignore[return-value]


def _make_due() -> None:
    with session_scope() as db:
        db.execute(update(jobs.Job).values(run_at=func.now()))


def test_a_failed_email_is_retried_and_then_forgotten(monkeypatch: pytest.MonkeyPatch) -> None:
    create_member("owner@example.com")
    original = console_backend.send

    def broken(_email: Any) -> None:
        raise ConnectionError("el servicio de mails no responde")

    monkeypatch.setattr(console_backend, "send", broken)
    response = make_client().post(
        "/api/v1/auth/password-reset", json={"email": "owner@example.com"}
    )
    assert response.status_code == 202

    job = _job()
    assert job.kind == "email"
    assert (job.attempts, job.done_at, job.failed_at) == (1, None, None)
    assert "no responde" in (job.last_error or "")
    assert job.payload["to"] == "owner@example.com"  # sigue guardado para reintentar
    with session_scope() as db:
        assert db.execute(select(OutboundMessage.status)).scalars().all() == ["FAILED"]

    # Vuelve el servicio: el reintento sale y el contenido (con el link) se borra.
    monkeypatch.setattr(console_backend, "send", original)
    _make_due()
    assert jobs.drain() == 1
    job = _job()
    assert job.done_at is not None
    assert job.payload == {}
    assert [m.to for m in console_backend.sent] == ["owner@example.com"]


def test_nothing_goes_out_if_the_change_is_not_saved() -> None:
    sent: list[dict[str, Any]] = []
    jobs.register("test.noop", sent.append)

    def save_and_fail() -> None:
        with session_scope() as db:
            jobs.enqueue(db, "test.noop", {"x": 1})
            raise RuntimeError("falla antes del commit")

    with pytest.raises(RuntimeError):
        save_and_fail()
    assert jobs.drain() == 0
    assert sent == []
    with session_scope() as db:
        jobs.enqueue(db, "test.noop", {"x": 2})
    assert sent == [{"x": 2}]  # en las pruebas se procesa apenas se guarda


def test_after_too_many_tries_it_stops() -> None:
    def always_fails(_payload: dict[str, Any]) -> None:
        raise ValueError("roto")

    jobs.register("test.broken", always_fails)
    with session_scope() as db:
        jobs.enqueue(db, "test.broken", {})
    for _ in range(jobs.MAX_ATTEMPTS):
        _make_due()
        jobs.drain()
    job = _job()
    assert job.attempts == jobs.MAX_ATTEMPTS
    assert job.failed_at is not None
    _make_due()
    assert jobs.drain() == 0  # ya no se intenta más


def test_backoff_grows_and_has_a_ceiling() -> None:
    assert 60 <= jobs.backoff(1).total_seconds() <= 72
    assert 480 <= jobs.backoff(4).total_seconds() <= 576
    assert jobs.backoff(30).total_seconds() <= 360 * 60 * 1.2


def test_the_attempt_limit_is_shared_by_every_server() -> None:
    """Dos servidores (dos limitadores) cuentan en la misma base: el tope no se duplica."""
    server_a, server_b = RateLimiter(), RateLimiter()
    assert all(server_a.hit("login:ip:1.2.3.4", 3, 60) for _ in range(2))
    assert server_b.hit("login:ip:1.2.3.4", 3, 60) is True
    assert server_a.hit("login:ip:1.2.3.4", 3, 60) is False
    assert server_b.hit("login:ip:1.2.3.4", 3, 60) is False
    assert server_b.hit("login:ip:5.6.7.8", 3, 60) is True  # otra clave, otra cuenta
    with session_scope() as db:
        assert db.execute(select(func.count()).select_from(RateLimitHit)).scalar_one() == 4


def test_every_kind_of_job_has_who_handles_it() -> None:
    """Al armar la app quedan registrados todos los manejadores (si falta uno, la tarea se
    reintentaría hasta fallar y el mail o aviso no saldría nunca)."""
    make_client()
    assert {"email", "chat.mention", "todo.assigned"} <= set(jobs._handlers)
