"""Audit-Log. Phase 5: unveränderlich, Einträge über Prüfsummen verkettet.

Jeder Eintrag bekommt `hash = SHA-256(vorheriger hash + Inhalt)`. Versiegelt wird nachträglich
in Reihenfolge der IDs (`seal`) – so entsteht auch bei gleichzeitigen Schreibern keine
Gabelung. Trigger in der Datenbank verbieten Ändern und Löschen versiegelter Einträge; wer die
Datei direkt manipuliert, fällt bei `verify` auf.

Datenschutz (#72): Mit einer Frist verschwinden nur die ältesten Einträge. Die Prüfsumme des
letzten gelöschten bleibt als Kontrollpunkt, dort beginnt die Prüfung. Beim Löschen einer Person
ersetzt `rewrite` ihren Namen und rechnet die Kette ab dem ersten geänderten Eintrag neu – nur
nach bestandener Prüfung; alte und neue Prüfsumme hält der Aufrufer im Log fest.
"""

import hashlib
import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from tesseract.db.models import AuditEntry, Setting, utcnow

GENESIS = "0" * 64
CHECKPOINT = "audit_checkpoint"


class ChainBroken(Exception):
    """Die Kette ist schon beschädigt – dann nichts neu berechnen, sonst fiele es nie auf."""


_seal_lock = threading.Lock()


def record(
    db: Session,
    *,
    actor: str,
    action: str,
    target: str = "",
    details: dict[str, Any] | None = None,
    ip: str | None = None,
) -> AuditEntry:
    """Legt einen Eintrag an. Commit übernimmt der Aufrufer – so landet er in derselben
    Transaktion wie die Änderung selbst."""
    entry = AuditEntry(actor=actor, action=action, target=target, details=details or {}, ip=ip)
    db.add(entry)
    return entry


def entry_hash(prev: str, e: AuditEntry) -> str:
    content = [
        prev,
        e.id,
        e.created_at.isoformat(timespec="microseconds"),
        e.actor,
        e.action,
        e.target,
        e.details or {},
        e.ip,
    ]
    raw = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def checkpoint(db: Session) -> dict[str, Any]:
    """{last_id, hash, removed, at} der nach Frist gelöschten Einträge, sonst leer."""
    row = db.get(Setting, CHECKPOINT)
    return dict(row.value) if row else {}


def seal(db: Session) -> int:
    """Versiegelt alle noch offenen Einträge (in ID-Reihenfolge) und committet."""
    with _seal_lock:
        last = db.scalar(
            select(AuditEntry.hash)
            .where(AuditEntry.hash.is_not(None))
            .order_by(AuditEntry.id.desc())
            .limit(1)
        )
        prev = last or checkpoint(db).get("hash") or GENESIS
        count = 0
        for e in db.scalars(
            select(AuditEntry).where(AuditEntry.hash.is_(None)).order_by(AuditEntry.id)
        ):
            e.prev_hash = prev
            e.hash = prev = entry_hash(prev, e)
            count += 1
        if count:
            db.commit()
        return count


def verify(db: Session) -> dict[str, Any]:
    """Prüft die ganze Kette. Gibt den ersten kaputten Eintrag zurück."""
    point = checkpoint(db)
    prev = point.get("hash") or GENESIS
    extra = {"removed": point.get("removed", 0), "removed_until": point.get("until")}
    checked = 0
    for e in db.scalars(
        select(AuditEntry).where(AuditEntry.hash.is_not(None)).order_by(AuditEntry.id)
    ):
        if e.prev_hash != prev or e.hash != entry_hash(prev, e):
            return {"ok": False, "checked": checked, "broken_id": e.id, "last_hash": prev, **extra}
        prev = e.hash
        checked += 1
    return {"ok": True, "checked": checked, "broken_id": None, "last_hash": prev, **extra}


@contextmanager
def _unlocked(db: Session) -> Iterator[None]:
    """Sperre gegen Ändern und Löschen für eine Transaktion aufheben. Schlägt etwas fehl, macht
    das Zurückrollen auch das Entfernen der Trigger rückgängig."""
    # erst schreiben, damit die Transaktion offen ist, bevor die Trigger fallen
    db.execute(text("UPDATE settings SET key = key WHERE 0"))
    triggers = db.execute(
        text(
            "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'audit_log'"
        )
    ).all()
    try:
        for name, _ in triggers:
            db.execute(text(f'DROP TRIGGER "{name}"'))
        yield
        db.flush()
        for _, sql in triggers:
            db.execute(text(sql))
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _expired(db: Session, before: datetime) -> int | None:
    """ID des letzten Eintrags, der nach Frist weg darf. Der neueste bleibt immer stehen, damit
    seine ID nicht neu vergeben wird."""
    kept = db.scalar(select(func.min(AuditEntry.id)).where(AuditEntry.created_at >= before))
    newest = db.scalar(select(func.max(AuditEntry.id)))
    limit = kept if kept is not None else newest
    if limit is None:
        return None
    return db.scalar(select(func.max(AuditEntry.id)).where(AuditEntry.id < limit))


def count_expired(db: Session, before: datetime) -> int:
    last = _expired(db, before)
    if last is None:
        return 0
    return db.scalar(select(func.count()).where(AuditEntry.id <= last)) or 0


def prune(db: Session, before: datetime) -> int:
    """Einträge vor `before` löschen und den Kontrollpunkt setzen. Committet."""
    if _expired(db, before) is None:
        return 0
    seal(db)
    with _seal_lock:
        last = db.get(AuditEntry, _expired(db, before))
        point = checkpoint(db)
        value = {
            "last_id": last.id,
            "hash": last.hash,
            "until": last.created_at.isoformat(),
            "at": utcnow().isoformat(),
        }
        with _unlocked(db):
            n = db.execute(
                delete(AuditEntry)
                .where(AuditEntry.id <= value["last_id"])
                .execution_options(synchronize_session=False)
            ).rowcount
            value["removed"] = point.get("removed", 0) + n
            row = db.get(Setting, CHECKPOINT)
            if row is None:
                db.add(Setting(key=CHECKPOINT, value=value))
            else:
                row.value = value
        db.expire_all()
        return n


def rewrite(db: Session, change: Callable[[AuditEntry], dict[str, Any] | None]) -> dict[str, Any]:
    """Einträge ändern (`change` liefert neue Felder oder None) und die Kette neu rechnen.
    Committet. Ergebnis: Anzahl, alte und neue letzte Prüfsumme."""
    seal(db)
    state = verify(db)
    if not state["ok"]:
        raise ChainBroken(f"Audit-Log ist bei Eintrag #{state['broken_id']} beschädigt")
    with _seal_lock:
        prev, changed = checkpoint(db).get("hash") or GENESIS, 0
        with _unlocked(db):
            for e in db.scalars(
                select(AuditEntry).where(AuditEntry.hash.is_not(None)).order_by(AuditEntry.id)
            ):
                fields = change(e)
                if fields:
                    changed += 1
                    for k, v in fields.items():
                        setattr(e, k, v)
                if changed:
                    e.prev_hash = prev
                    e.hash = entry_hash(prev, e)
                prev = e.hash
        return {"entries": changed, "old_hash": state["last_hash"], "new_hash": prev}
