"""Cola de tareas en la base (mails y avisos al teléfono), con reintentos.

Antes se mandaban en segundo plano dentro del mismo servidor: si se reiniciaba justo, el mail
se perdía. Ahora la tarea se anota en la tabla ``jobs`` en la MISMA transacción que el cambio
que la origina (si el cambio no se guarda, no sale nada) y se procesa después del commit.

- Si falla, se reintenta más tarde: 1, 2, 4, 8… minutos (con un poco de azar), hasta 8 veces.
- Varios servidores pueden procesar a la vez sin pisarse (``FOR UPDATE SKIP LOCKED``).
- Lo que quedó pendiente (servidor dormido o reiniciado) se retoma al arrancar, en cada
  llamado diario de recordatorios y cada minuto mientras el servidor está despierto.
- Al terminar se borra el contenido (puede traer links de un solo uso); queda el registro.
"""

import logging
import random
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import BigInteger, Index, SmallInteger, String, Text, event, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.db import AppSession, Base, session_scope
from app.core.security import utcnow

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 8
# En las pruebas se procesa en el momento (como antes las BackgroundTasks): lo activa conftest.
INLINE = False
Handler = Callable[[dict[str, Any]], None]
_handlers: dict[str, Handler] = {}


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_due", "run_at", postgresql_where="done_at IS NULL AND failed_at IS NULL"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    run_at: Mapped[datetime] = mapped_column(server_default=func.now())
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    done_at: Mapped[datetime | None]
    failed_at: Mapped[datetime | None]  # se agotaron los reintentos


def register(kind: str, handler: Handler) -> None:
    """Cada módulo registra cómo se hace su tarea (``"email"``, ``"chat.mention"``…)."""
    _handlers[kind] = handler


_PENDING = "jobs_pending"


def enqueue(db: AppSession, kind: str, payload: dict[str, Any]) -> None:
    """Anota la tarea en la transacción en curso; se procesa después del commit."""
    db.add(Job(kind=kind, payload=payload, run_at=utcnow()))
    db.info[_PENDING] = True


def backoff(attempts: int) -> timedelta:
    """1, 2, 4, 8… minutos (tope 6 h), con hasta un 20 % de azar para no reintentar todos juntos."""
    minutes = min(2 ** (attempts - 1), 360)
    return timedelta(minutes=minutes * (1 + random.random() / 5))  # noqa: S311


def _claim() -> tuple[int, str, dict[str, Any], int] | None:
    with session_scope() as db:
        job = db.execute(
            select(Job)
            .where(Job.done_at.is_(None), Job.failed_at.is_(None), Job.run_at <= utcnow())
            .order_by(Job.run_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if job is None:
            return None
        # Se "reserva" corriéndola un rato: si este proceso muere, otro la retoma después.
        job.attempts += 1
        job.run_at = utcnow() + backoff(job.attempts)
        return job.id, job.kind, dict(job.payload), job.attempts


def _finish(job_id: int, error: str | None, attempts: int) -> None:
    with session_scope() as db:
        job = db.get(Job, job_id)
        if job is None:
            return
        if error is None:
            job.done_at, job.payload, job.last_error = utcnow(), {}, None
        else:
            job.last_error = error[:2000]
            if attempts >= MAX_ATTEMPTS:
                job.failed_at, job.payload = utcnow(), {}


def drain(limit: int = 50) -> int:
    """Procesa las tareas vencidas (hasta ``limit``). Devuelve cuántas salieron bien."""
    done = 0
    for _ in range(limit):
        claimed = _claim()
        if claimed is None:
            break
        job_id, kind, payload, attempts = claimed
        handler = _handlers.get(kind)
        try:
            if handler is None:
                raise LookupError(f"sin manejador para {kind}")
            handler(payload)
        except Exception as exc:  # se reintenta más tarde
            log.warning("job %s (%s) falló, intento %s: %r", job_id, kind, attempts, exc)
            _finish(job_id, repr(exc), attempts)
            continue
        _finish(job_id, None, attempts)
        done += 1
    return done


# --- Disparadores ------------------------------------------------------------------------

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="jobs")
_draining = threading.local()


def _safe_drain() -> None:
    if getattr(_draining, "active", False):
        return
    _draining.active = True
    try:
        drain()
    except Exception:
        log.exception("jobs drain failed")
    finally:
        _draining.active = False


def _after_commit(session: Session) -> None:
    if not session.info.pop(_PENDING, False):
        return
    if INLINE:
        _safe_drain()
    else:
        _executor.submit(_safe_drain)


def _ticker() -> None:
    stop = threading.Event()
    while not stop.wait(60):
        _safe_drain()


def install() -> None:
    """Se llama una vez al armar la app."""
    if not event.contains(AppSession, "after_commit", _after_commit):
        event.listen(AppSession, "after_commit", _after_commit)
        event.listen(AppSession, "after_soft_rollback", lambda s, _p: s.info.pop(_PENDING, None))
    if not INLINE and not any(t.name == "jobs-ticker" for t in threading.enumerate()):
        threading.Thread(target=_ticker, name="jobs-ticker", daemon=True).start()
        _executor.submit(_safe_drain)  # lo que quedó pendiente de antes
