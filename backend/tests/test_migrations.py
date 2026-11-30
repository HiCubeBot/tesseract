"""Migrationen dürfen keine Daten verlieren.

SQLite baut Tabellen bei manchen Änderungen neu (Batch: kopieren, alte löschen, umbenennen).
Mit aktiven Fremdschlüsseln löschte das DROP von `hosts` per ON DELETE CASCADE alle
Freigaben, Bereiche, Pfade und Versionen – nach jedem Update waren die Zugriffsrechte weg.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from tesseract.config import Settings
from tesseract.db import MIGRATIONS_DIR, make_engine, run_migrations

CHILDREN = ("host_grants", "host_paths", "host_areas", "host_versions", "person_groups", "devices")


def _upgrade(engine, rev: str) -> None:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, rev)


def _insert(conn, table: str, **vals) -> None:
    """Zeile mit Platzhaltern für alle Pflichtspalten ohne Standardwert."""
    row = dict(vals)
    for _, name, typ, notnull, default, pk in conn.execute(text(f"PRAGMA table_info({table})")):
        if name in row or pk or not notnull or default is not None:
            continue
        t = (typ or "").upper()
        if "INT" in t or "BOOL" in t:
            row[name] = 0
        elif "DATE" in t:
            row[name] = "2026-01-01 00:00:00"
        elif "JSON" in t:
            row[name] = "[]"
        else:
            row[name] = f"x-{name}"
    cols = ",".join(row)
    conn.execute(
        text(f"INSERT INTO {table} ({cols}) VALUES ({','.join(':' + k for k in row)})"), row
    )


def test_upgrade_keeps_grants_and_history(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path, static_dir=None)
    engine = make_engine(settings)
    _upgrade(engine, "0032")
    with engine.begin() as c:
        _insert(c, "nodes", id=1, name="local", kind="local")
        _insert(
            c, "hosts", id=1, domain="a.example.org", node_id=1, upstream_host="h", upstream_port=80
        )
        _insert(c, "groups", id=5, name="Familie")
        _insert(c, "persons", id=7, name="Anna")
        _insert(c, "person_groups", person_id=7, group_id=5)
        _insert(c, "host_grants", host_id=1, group_id=5)
        _insert(c, "host_grants", host_id=1, person_id=7)
        _insert(c, "devices", person_id=7, name="iPhone", fingerprint="ab", serial="1")
        _insert(c, "host_paths", host_id=1, path="/admin")
        _insert(c, "host_areas", host_id=1, paths='["/api"]')
        _insert(c, "host_versions", host_id=1, version=1, snapshot="{}")
        before = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in CHILDREN}
    assert all(before.values())

    run_migrations(engine)

    with engine.connect() as c:
        after = {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in CHILDREN}
        # Fremdschlüssel sind danach wieder an
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    assert after == before
