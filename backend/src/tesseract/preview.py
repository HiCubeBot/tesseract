"""Vorschaubilder der Hosts (optional).

Ein eigener Dienst (Gotenberg, Compose-Profil „preview“) öffnet das Ziel des Hosts in einem
Chromium und liefert ein Bildschirmfoto. Aufgenommen wird direkt am Ziel, ohne Caddy und ohne
Anmeldung – zu sehen ist also, was der Dienst ohne Anmeldung zeigt (oft seine Anmeldeseite).

- Hosts des lokalen Nodes: der Controller fragt den Dienst selbst (Einstellung `preview_url`,
  leer = Funktion aus).
- Hosts anderer Nodes: der Agent macht das Bild mit dem Dienst auf seinem Node
  (`TESSERACT_AGENT_PREVIEW_URL`) – nur er erreicht das Ziel.
- Täglich neu und auf Knopfdruck; schlägt es fehl, bleibt das letzte Bild stehen.
"""

import asyncio
import base64
import logging
from datetime import datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract import nodes as node_svc
from tesseract.agent_tasks import supports_tasks
from tesseract.db.models import Host, HostPreview, utcnow
from tesseract.services import get_general

log = logging.getLogger("tesseract.preview")

WIDTH, HEIGHT = 1280, 800
TIMEOUT = 45.0
MAX_BYTES = 3 * 1024 * 1024
MAX_AGE = timedelta(hours=24)
# nach einem Fehler erst später wieder versuchen
RETRY = timedelta(hours=6)
CHECK_EVERY = 600.0
MIN_AGENT = (1, 45, 0)


class PreviewError(Exception):
    pass


def target_url(host: Host) -> str:
    name = f"[{host.upstream_host}]" if ":" in host.upstream_host else host.upstream_host
    return f"{host.upstream_scheme}://{name}:{host.upstream_port}/"


def check_image(data: bytes) -> bytes:
    if not data.startswith(b"\xff\xd8\xff"):
        raise PreviewError("Antwort ist kein JPEG-Bild")
    if len(data) > MAX_BYTES:
        raise PreviewError("Bild ist zu groß")
    return data


async def screenshot(service: str, url: str, transport=None) -> bytes:
    """Bildschirmfoto über Gotenberg (`/forms/chromium/screenshot/url`)."""
    fields = {
        "url": url,
        "width": str(WIDTH),
        "height": str(HEIGHT),
        # nur der sichtbare Ausschnitt, nicht die ganze Seite
        "clip": "true",
        "format": "jpeg",
        "quality": "70",
        # Single-Page-Apps brauchen nach dem Laden noch einen Moment
        "waitDelay": "3s",
        # Anmeldeseiten kommen oft mit 401/403 und sollen aufs Bild; nur bei 5xx abbrechen
        "failOnHttpStatusCodes": "[599]",
    }
    try:
        async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as c:
            r = await c.post(
                f"{service.rstrip('/')}/forms/chromium/screenshot/url",
                files={k: (None, v) for k, v in fields.items()},
            )
    except httpx.HTTPError as e:
        raise PreviewError(f"Vorschau-Dienst nicht erreichbar: {e or type(e).__name__}") from e
    if r.status_code != 200:
        raise PreviewError(f"Vorschau-Dienst antwortet {r.status_code}: {r.text[:150]}")
    return check_image(r.content)


async def _capture(app, node_id: int, local: bool, agent_ok: bool, service: str, url: str) -> bytes:
    if local:
        return await screenshot(service, url, getattr(app.state, "preview_transport", None))
    if not agent_ok:
        raise PreviewError("Agent zu alt für Vorschaubilder (ab 1.45.0)")
    r = await app.state.agent_tasks.run(
        node_id,
        "preview",
        {"url": url, "width": WIDTH, "height": HEIGHT},
        timeout=TIMEOUT + 10,
    )
    if r is None:
        raise PreviewError("Agent antwortet nicht")
    if not r.get("ok"):
        raise PreviewError(str(r.get("error") or "unbekannter Fehler"))
    try:
        data = base64.b64decode(str(r.get("image") or ""), validate=True)
    except ValueError as e:
        raise PreviewError("Antwort des Agents ist kein Bild") from e
    return check_image(data)


async def refresh(app, host_id: int) -> None:
    """Neues Bild aufnehmen und speichern. Fehler landen in der Zeile, nicht als Ausnahme."""
    with app.state.db.sessionmaker() as db:
        host = db.get(Host, host_id)
        service = get_general(db)["preview_url"]
        if host is None or not service:
            return
        node, url = host.node, target_url(host)
        node_id, local = node.id, not node.is_agent
        agent_ok = supports_tasks(node, MIN_AGENT)
        offline = not local and node_svc.state(node, utcnow()) == "offline"
    image, error = None, None
    try:
        if offline:
            raise PreviewError("Node getrennt")
        image = await _capture(app, node_id, local, agent_ok, service, url)
    except PreviewError as e:
        error = str(e)[:300]
    with app.state.db.sessionmaker() as db:
        if db.get(Host, host_id) is None:  # inzwischen gelöscht
            return
        row = db.get(HostPreview, host_id)
        if row is None:
            row = HostPreview(host_id=host_id, url=url)
            db.add(row)
        row.tried_at, row.error = utcnow(), error
        if image is not None:
            row.image, row.taken_at = image, row.tried_at
        elif row.url != url:
            # Bild eines anderen Ziels nicht weiter zeigen
            row.image, row.taken_at = None, None
        row.url = url
        db.commit()


def due(db: Session, now: datetime | None = None) -> list[int]:
    """Hosts, deren Bild fehlt, veraltet ist oder ein anderes Ziel zeigt."""
    now = now or utcnow()
    rows = {
        r.host_id: r
        for r in db.execute(
            select(HostPreview.host_id, HostPreview.url, HostPreview.taken_at, HostPreview.tried_at)
        )
    }
    out = []
    for h in db.scalars(select(Host).where(Host.enabled.is_(True), Host.draft.is_(False))):
        r = rows.get(h.id)
        if r is not None and r.url == target_url(h):
            if r.taken_at is not None and now - r.taken_at < MAX_AGE:
                continue
            if now - r.tried_at < RETRY:
                continue
        out.append(h.id)
    return out


def meta(db: Session, host: Host) -> dict[str, Any]:
    row = db.get(HostPreview, host.id)
    return {
        "enabled": bool(get_general(db)["preview_url"]),
        "image": row is not None and row.image is not None,
        "taken_at": row.taken_at if row else None,
        "error": row.error if row else None,
    }


async def watch(app, interval: float = CHECK_EVERY) -> None:
    while True:
        await asyncio.sleep(min(interval, 60.0))
        try:
            with app.state.db.sessionmaker() as db:
                todo = due(db) if get_general(db)["preview_url"] else []
            # nacheinander: ein Chromium genügt, die Bilder haben keine Eile
            for host_id in todo:
                await refresh(app, host_id)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover – die Schleife darf nie sterben
            log.exception("Vorschaubilder: Fehler")
        await asyncio.sleep(interval)
