"""El arranque rápido: solo corre Alembic si la base está atrás del código."""

import importlib.util
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "migrate_if_needed", BACKEND / "scripts" / "migrate_if_needed.py"
)
assert _spec is not None
assert _spec.loader is not None
migrate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migrate)


def test_reads_the_same_head_as_alembic() -> None:
    """Si alguien escribe una migración con otra forma, esto avisa antes del deploy."""
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    assert migrate.head_revision() == ScriptDirectory.from_config(config).get_current_head()


def _write(folder: Path, name: str, rev: str, down: str | None) -> None:
    down_text = f'"{down}"' if down else "None"
    (folder / f"{name}.py").write_text(
        f'revision: str = "{rev}"\ndown_revision: str | None = {down_text}\n', encoding="utf-8"
    )


def test_two_heads_or_an_odd_file_mean_run_alembic(tmp_path: Path) -> None:
    _write(tmp_path, "a", "0001", None)
    _write(tmp_path, "b", "0002", "0001")
    assert migrate.head_revision(tmp_path) == "0002"
    _write(tmp_path, "c", "0003", "0001")  # dos cabezas: no adivinar
    assert migrate.head_revision(tmp_path) is None
    (tmp_path / "c.py").write_text("algo distinto\n", encoding="utf-8")
    assert migrate.head_revision(tmp_path) is None


def test_up_to_date_skips_alembic(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setenv("MIGRATOR_DATABASE_URL", "postgresql://x@localhost/x")
    monkeypatch.setattr(migrate, "head_revision", lambda: "0037")
    monkeypatch.setattr(migrate.subprocess, "call", lambda args: calls.append(args) or 0)

    monkeypatch.setattr(migrate, "database_revision", lambda _url: "0037")
    assert migrate.main() == 0
    assert calls == []

    monkeypatch.setattr(migrate, "database_revision", lambda _url: "0036")
    assert migrate.main() == 0
    assert calls[-1][-3:] == ["alembic", "upgrade", "head"]

    def unreachable(_url: str) -> str:
        raise OSError("sin conexión")

    monkeypatch.setattr(migrate, "database_revision", unreachable)
    migrate.main()
    assert len(calls) == 2  # en la duda, Alembic
