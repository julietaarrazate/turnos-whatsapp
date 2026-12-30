"""Migra al arrancar solo si hace falta (Render free no tiene paso previo al deploy).

``alembic upgrade head`` carga Alembic, SQLAlchemy y todos los modelos aunque no haya nada que
migrar: en el servidor gratuito eso eran ~15 s de cada despertar. Acá se compara la revisión de
la base (una consulta) con la última de ``migrations/versions`` (leyendo los archivos, sin
importarlos) y solo si difieren se corre Alembic. Si algo no se puede verificar, se migra igual:
en la duda, el camino seguro de siempre.

Uso (Dockerfile): ``python scripts/migrate_if_needed.py && exec uvicorn ...``
"""

import os
import re
import subprocess
import sys
from pathlib import Path

VERSIONS = Path(__file__).resolve().parent.parent / "migrations" / "versions"
_REV = re.compile(r'^revision: str = "([^"]+)"', re.MULTILINE)
_DOWN = re.compile(r'^down_revision: str \| None = (?:"([^"]+)"|None)', re.MULTILINE)


def head_revision(folder: Path = VERSIONS) -> str | None:
    """La única revisión que ninguna otra tiene como anterior. None si no es una sola."""
    revisions: set[str] = set()
    parents: set[str] = set()
    for path in folder.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        rev, down = _REV.search(text), _DOWN.search(text)
        if rev is None or down is None:
            return None  # un archivo con otra forma: no adivinar
        revisions.add(rev.group(1))
        if down.group(1):
            parents.add(down.group(1))
    heads = revisions - parents
    return heads.pop() if len(heads) == 1 else None


def database_revision(url: str) -> str | None:
    import psycopg  # noqa: PLC0415 (solo acá; es liviano comparado con Alembic)

    dsn = re.sub(r"^postgres(ql)?(\+psycopg)?://", "postgresql://", url)
    with psycopg.connect(dsn, connect_timeout=30) as conn:
        row = conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
    return row[0] if row else None


def main() -> int:
    url = os.environ.get("MIGRATOR_DATABASE_URL", "")
    head = head_revision()
    try:
        current = database_revision(url) if url and head else None
    except Exception as exc:  # sin tabla, sin conexión, etc.: que decida Alembic
        print(f"migraciones: no se pudo verificar ({type(exc).__name__}); se corre Alembic")
        current = None
    if head is not None and current == head:
        print(f"migraciones: la base ya está en {head}, nada que hacer")
        return 0
    print(f"migraciones: base en {current}, código en {head}: alembic upgrade head")
    return subprocess.call([sys.executable, "-m", "alembic", "upgrade", "head"])


if __name__ == "__main__":
    sys.exit(main())
