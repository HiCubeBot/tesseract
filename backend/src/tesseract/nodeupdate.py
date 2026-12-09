"""Nodes nach einer neuen Version aus dem Controller aktualisieren (#30).

Ablauf (nur Agent-Nodes mit dem optionalen Updater-Dienst, Compose-Profil `updater`):

1. „Aktualisieren“ bzw. „Alle aktualisieren“ setzt die Zielversion (= Version des Controllers)
   und den Stand `queued`. Es läuft immer nur ein Node gleichzeitig (gestaffelt): `step()`
   holt den nächsten wartenden Node erst, wenn keiner mehr läuft.
2. Stand `requested`: die Antwort auf die Statusmeldung des Agents enthält `update_to`. Der
   Agent schreibt die Version in das gemeinsame Volume (`/update/request`) – er selbst hat
   keinen Zugriff auf Docker.
3. Der Updater prüft das Format, setzt `TESSERACT_VERSION` in der `.env`, lädt die Images und
   startet Caddy und Agent neu. Meldet sich der neue Agent nicht binnen 3 Minuten (Datei
   `/update/ok`), stellt er die alte Version wieder her.
4. Meldet der Agent die Zielversion, ist der Node fertig (`done`). Meldet der Updater einen
   Fehler oder ein Zurückrollen, oder vergehen 10 Minuten, ist er `failed` – wartende Nodes
   werden dann nicht mehr angefasst.
"""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract import __version__, audit
from tesseract.db.models import Node, utcnow

TIMEOUT = timedelta(minutes=10)
FAILED_PREFIXES = ("fehler", "zurueck")


def parse(version: str | None) -> tuple[int, ...] | None:
    """„1.37.0“ → (1, 37, 0); alles andere (latest, dev …) → None."""
    if not version:
        return None
    parts = version.strip().lstrip("v").split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def controller_version() -> str:
    return __version__


def outdated(node: Node) -> bool:
    """Agent-Node mit älterer Version als der Controller."""
    if not node.is_agent or not node.joined:
        return False
    have, want = parse(node.agent_version), parse(controller_version())
    return have is not None and want is not None and have < want


def blocker(node: Node) -> str | None:
    """Warum dieser Node nicht aus dem Controller aktualisiert werden kann (None = geht)."""
    if not node.is_agent:
        return "Der lokale Node wird mit dem Controller aktualisiert (docker compose pull)"
    if not node.joined:
        return "Node ist noch nicht beigetreten"
    if not outdated(node):
        return "Node ist schon auf dem Stand des Controllers"
    if not node.updater:
        return "Auf dem Node läuft kein Updater (Compose-Profil „updater“)"
    if node.update_state in ("queued", "requested"):
        return "Update läuft schon"
    return None


def queue(db: Session, node: Node, actor: str, ip: str | None = None) -> None:
    node.update_target = controller_version()
    node.update_state = "queued"
    node.update_requested_at = None
    node.update_message = None
    node.updater_result = None
    audit.record(
        db,
        actor=actor,
        action="node_update_started",
        target=node.name,
        ip=ip,
        details={"from": node.agent_version, "to": node.update_target},
    )


def record(node: Node, report: dict[str, Any] | None) -> None:
    """Angaben des Agents zum Updater übernehmen."""
    if report is None:
        return
    node.updater = bool(report.get("available"))
    result = report.get("result")
    node.updater_result = str(result)[:255] if result else None


def _finish(db: Session, node: Node, state: str, message: str | None) -> None:
    node.update_state = state
    node.update_message = (message or "")[:255] or None
    audit.record(
        db,
        actor="system",
        action="node_update_done" if state == "done" else "node_update_failed",
        target=node.name,
        details={"to": node.update_target, "version": node.agent_version, "error": message},
    )


def step(
    db: Session, ack: dict[int, str | None] | None = None, now: datetime | None = None
) -> None:
    """Stände weiterschalten (Commit macht der Aufrufer).

    `ack`: Node-ID → Version, die der Agent gerade an den Updater übergeben hat (aus seiner
    Statusmeldung). Erst danach zählt eine Fehlermeldung des Updaters – sonst könnte ein altes
    Ergebnis den neuen Versuch sofort scheitern lassen."""
    now = now or utcnow()
    ack = ack or {}
    running = list(db.scalars(select(Node).where(Node.update_state == "requested")))
    for node in running:
        if node.agent_version == node.update_target:
            _finish(db, node, "done", None)
            continue
        result = node.updater_result or ""
        word, _, rest = result.partition(" ")
        version = rest.split(" ", 1)[0]
        if (
            ack.get(node.id) == node.update_target
            and word in FAILED_PREFIXES
            and version == node.update_target
        ):
            _finish(db, node, "failed", rest.partition(" ")[2] or result)
            continue
        if node.update_requested_at and now - node.update_requested_at > TIMEOUT:
            _finish(db, node, "failed", "Keine Rückmeldung nach 10 Minuten")
    failed = [n for n in running if n.update_state == "failed"]
    if failed:
        # Rollout anhalten: wartende Nodes nicht mehr anfassen
        for node in db.scalars(select(Node).where(Node.update_state == "queued")):
            node.update_state = None
            node.update_message = f"Abgebrochen, weil {failed[0].name} fehlschlug"
        return
    if any(n.update_state == "requested" for n in running):
        return
    nxt = db.scalars(
        select(Node).where(Node.update_state == "queued").order_by(Node.name).limit(1)
    ).first()
    if nxt is not None:
        nxt.update_state = "requested"
        nxt.update_requested_at = now
