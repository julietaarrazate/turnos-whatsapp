"""Límite de intentos (rate limiting) guardado en la base: compartido entre servidores.

Antes vivía en la memoria de cada servidor; con dos servidores, cada uno contaba por su lado y
el límite real se duplicaba (D-15). Ahora cada intento es una fila: se cuentan los de la ventana
y, si no se llegó al tope, se anota uno más. Un candado por clave (advisory lock) hace que dos
pedidos simultáneos no se cuelen a la vez. Las filas viejas se borran solas de a poco.
"""

import random
from datetime import datetime, timedelta

from sqlalchemy import BigInteger, Index, String, delete, func, select, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import get_settings
from app.core.db import Base, session_scope
from app.core.errors import AppError
from app.core.security import utcnow

KEEP = timedelta(days=1)  # la ventana más larga que se usa es de una hora


class RateLimitHit(Base):
    """Un intento: de quién (la clave: IP, email, ruta…) y cuándo. No es de una organización."""

    __tablename__ = "rate_limit_hits"
    __table_args__ = (Index("ix_rate_limit_hits_key_at", "key", "at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(300))
    at: Mapped[datetime] = mapped_column(server_default=func.now())


class RateLimiter:
    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Registra un intento. Devuelve False si se superó el límite en la ventana."""
        key = key[:300]
        now = utcnow()
        with session_scope() as db:
            # Un intento a la vez por clave (se libera al terminar la transacción).
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})
            count = db.execute(
                select(func.count())
                .select_from(RateLimitHit)
                .where(
                    RateLimitHit.key == key,
                    RateLimitHit.at > now - timedelta(seconds=window_seconds),
                )
            ).scalar_one()
            if count >= limit:
                return False
            db.add(RateLimitHit(key=key, at=now))
            if random.random() < 0.01:  # noqa: S311 (no es seguridad: solo limpieza)
                db.execute(delete(RateLimitHit).where(RateLimitHit.at < now - KEEP))
        return True

    def reset(self) -> None:
        with session_scope() as db:
            db.execute(delete(RateLimitHit))


limiter = RateLimiter()


def enforce(key: str, limit: int, window_seconds: int) -> None:
    if get_settings().rate_limit_enabled and not limiter.hit(key, limit, window_seconds):
        raise AppError(429, "rate_limited", "Demasiados intentos. Probá de nuevo en unos minutos.")
