"""Verbindungsstand der eingebundenen Dienste (#73): Gotenberg, Anubis, Authelia, Log-Speicher
und Cloudflare.

Gotenberg, Anubis und Authelia laufen je Node – geprüft wird von jedem Node aus, dessen Hosts
sie nutzen: beim lokalen Node prüft der Controller, bei Agent-Nodes der Agent (Aufgabe
„service“, ab 1.49). Der letzte Stand liegt in der Datenbank, damit die Seite ihn sofort zeigt.
"""

import asyncio
import json
import re
import socket
import ssl
from dataclasses import dataclass
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract import nodes as node_svc
from tesseract.agent_tasks import supports_tasks
from tesseract.db.models import Host, Node, Setting, utcnow
from tesseract.services import get_general

SETTING = "integration_status"
MIN_AGENT = (1, 49, 0)
URL_KEYS = {"preview": "preview_url", "anubis": "anubis_url", "authelia": "authelia_url"}
KINDS = (*URL_KEYS, "logstore", "cloudflare")
NAMES = {"preview": "Gotenberg", "anubis": "Anubis", "authelia": "Authelia"}
PROFILES = {"preview": "preview", "anubis": "anubis"}


@dataclass
class Result:
    node: str
    status: str  # ok | bad | unknown
    text: str
    hint: str = ""
    version: str = ""

    def out(self) -> dict[str, Any]:
        return {**self.__dict__, "at": utcnow().isoformat()}


# ---------- Prüfung (gleich im Agent: tesseract_agent.agent) ----------

PROBE_TIMEOUT = 5.0
PROBE_MAX = 64 * 1024


def _fetch(client: httpx.Client, url: str) -> tuple[int, str]:
    with client.stream("GET", url) as r:
        data = b""
        for chunk in r.iter_bytes():
            data += chunk
            if len(data) > PROBE_MAX:
                break
        return r.status_code, data[:PROBE_MAX].decode("utf-8", "replace")


def _reason(e: BaseException | None) -> str:
    """Ursache aus der Kette der Ausnahmen – httpx verpackt den eigentlichen Fehler."""
    if isinstance(e, httpx.TimeoutException):
        return "timeout"
    while e is not None:
        if isinstance(e, socket.gaierror):
            return "dns"
        if isinstance(e, ConnectionRefusedError):
            return "refused"
        if isinstance(e, ssl.SSLError):
            return "tls"
        e = e.__cause__ or e.__context__
    return "network"


def probe_service(
    kind: str, url: str, transport: httpx.BaseTransport | None = None
) -> dict[str, Any]:
    """Läuft unter der Adresse wirklich dieser Dienst? Meldet nur Grund und Status, nie den
    Inhalt der Antwort – der Test soll nicht zum Ausspähen interner Adressen taugen."""
    url = url.rstrip("/")
    paths = {
        "preview": "/health",
        # eingebaute Datei von Anubis; ohne Prüfung und ohne Cookie abrufbar
        "anubis": "/.within.website/x/cmd/anubis/static/robots.txt",
        "authelia": "/api/health",
    }
    try:
        with httpx.Client(transport=transport, timeout=PROBE_TIMEOUT) as c:
            code, text = _fetch(c, url + paths[kind])
            if kind == "anubis":
                ok = code == 200 and "user-agent:" in text.lower() and "<html" not in text.lower()
                return {"ok": ok, "reason": "" if ok else "wrong", "code": code}
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            state = data.get("status") if isinstance(data, dict) else None
            if kind == "authelia":
                ok = code == 200 and state == "OK"
                return {"ok": ok, "reason": "" if ok else "wrong", "code": code}
            details = data.get("details") if isinstance(data, dict) else None
            if state not in ("up", "down") or not isinstance(details, dict):
                return {"ok": False, "reason": "wrong", "code": code}
            chromium = details.get("chromium")
            if not isinstance(chromium, dict):
                return {"ok": False, "reason": "no_chromium", "code": code}
            if chromium.get("status") != "up":
                return {"ok": False, "reason": "chromium_down", "code": code}
            code, text = _fetch(c, f"{url}/version")
            version = text.strip() if code == 200 else ""
            if not re.fullmatch(r"v?\d[\w.\-+]{0,30}", version):
                version = ""
            return {"ok": True, "reason": "", "code": 200, "version": version}
    except (httpx.HTTPError, httpx.InvalidURL, OSError) as e:
        return {"ok": False, "reason": _reason(e), "code": None}


# ---------- Meldungen ----------


def explain(kind: str, node: str, r: dict[str, Any], agent: bool = False) -> Result:
    """Ergebnis einer Prüfung → Meldung mit nächstem Schritt."""
    if r.get("ok"):
        return Result(node, "ok", "verbunden", version=str(r.get("version") or "")[:32])
    profile = PROFILES.get(kind)
    texts = {
        "none": (
            "kein Vorschau-Dienst auf dem Node",
            "In der Compose-Datei des Nodes TESSERACT_AGENT_PREVIEW_URL setzen und das Profil "
            "„preview“ einschalten",
        ),
        "dns": (
            "Name nicht gefunden",
            f"Läuft der Container? Ist das Compose-Profil „{profile}“ eingeschaltet, und liegt er "
            "im selben Netz?"
            if profile
            else "Schreibweise prüfen. Läuft der Container, und liegt er im selben Netz?",
        ),
        "refused": ("Verbindung abgelehnt", "Port prüfen, und ob der Dienst schon gestartet ist"),
        "timeout": ("keine Antwort", "Adresse, Netz und Firewall prüfen"),
        "tls": (
            "TLS-Verbindung fehlgeschlagen",
            "http oder https? Bei https das Zertifikat prüfen",
        ),
        "wrong": (
            "Antwort passt nicht",
            f"Unter dieser Adresse läuft ein anderer Dienst, nicht {NAMES.get(kind, kind)}",
        ),
        "no_chromium": (
            "Gotenberg ohne Chromium",
            "Das Image mit Chromium verwenden, z. B. gotenberg/gotenberg:9-chromium",
        ),
        "chromium_down": ("Chromium startet nicht", "Logs des Gotenberg-Containers ansehen"),
    }
    text, hint = texts.get(str(r.get("reason")), ("nicht erreichbar", "Adresse und Netz prüfen"))
    return Result(node, "bad", text, hint)


# ---------- Ablauf ----------


def _uses(kind: str, h: Host) -> bool:
    if kind == "preview":
        return True
    if kind == "anubis":
        return h.bot_protection
    return h.authelia or any(a.authelia for a in h.areas) or any(r.authelia for r in h.net_rules)


def nodes_for(db: Session, kind: str) -> list[Node]:
    """Nodes, deren aktive Hosts den Dienst nutzen – sonst der lokale."""
    used = {
        h.node_id
        for h in db.scalars(select(Host).where(Host.enabled.is_(True), Host.draft.is_(False)))
        if _uses(kind, h)
    }
    nodes = [n for n in db.scalars(select(Node).order_by(Node.name)) if n.joined]
    return [n for n in nodes if n.id in used] or [n for n in nodes if not n.is_agent][:1]


async def check_nodes(app, db: Session, kind: str, url: str) -> list[Result]:
    transport = getattr(app.state, "integration_transport", None)
    now = utcnow()
    plan = [
        (n.id, n.name, n.is_agent, node_svc.state(n, now), supports_tasks(n, MIN_AGENT))
        for n in nodes_for(db, kind)
    ]

    async def one(node_id: int, name: str, agent: bool, state: str, new: bool) -> Result:
        if not agent:
            return explain(kind, name, await asyncio.to_thread(probe_service, kind, url, transport))
        if state in ("offline", "pending"):
            return Result(name, "unknown", "Node getrennt", "Prüfung, sobald er wieder da ist")
        if not new:
            return Result(name, "unknown", "Agent zu alt", "Für die Prüfung auf 1.49 aktualisieren")
        r = await app.state.agent_tasks.run(
            node_id, "service", {"service": kind, "url": url}, timeout=15
        )
        if r is None:
            return Result(
                name, "unknown", "Agent antwortet nicht", "Agent auf dem Node neu starten"
            )
        return explain(kind, name, r)

    return list(await asyncio.gather(*(one(*p) for p in plan)))


def check_logstore(app, url: str, tenant: str, kind: str) -> Result:
    """Schickt einen Test-Eintrag an Loki bzw. VictoriaLogs."""
    from tesseract import loki

    entry = {"ts": utcnow(), "node": "tesseract", "host": "-", "reason": "test"}
    name = loki.LABEL.get(kind, "Loki")
    try:
        loki.send(
            url, [{**entry, "msg": "Verbindungstest"}], tenant, app.state.loki_transport, kind
        )
    except httpx.HTTPError as e:
        return explain("logstore", name, {"reason": _reason(e)})
    except (httpx.InvalidURL, ValueError):
        return Result(
            name, "bad", "Test-Eintrag abgelehnt", "Art (Loki oder VictoriaLogs) und Mandant prüfen"
        )
    return Result(name, "ok", "verbunden")


def check_cloudflare(app, db: Session, settings) -> Result:
    from tesseract.dnsrecords import Cloudflare, DnsError
    from tesseract.services import cloudflare_token

    try:
        api = Cloudflare(cloudflare_token(db, settings), getattr(app.state, "dns_transport", None))
        zones = api._call("GET", "/zones", params={"per_page": 5})
    except DnsError as e:
        if "nicht erreichbar" in str(e):
            return Result("Cloudflare", "bad", "nicht erreichbar", "Internetzugang und DNS prüfen")
        return Result(
            "Cloudflare", "bad", "Token abgelehnt", "Token prüfen oder bei Cloudflare neu anlegen"
        )
    if not zones:
        return Result(
            "Cloudflare",
            "bad",
            "Token sieht keine Domain",
            "Dem Token „Zone · Zone · Lesen“ und „Zone · DNS · Bearbeiten“ geben",
        )
    return Result("Cloudflare", "ok", "verbunden")


# ---------- Stand ----------


def configured(general: dict[str, Any], kind: str) -> str:
    """Womit der Dienst eingerichtet ist – leer = nicht eingerichtet."""
    if kind == "cloudflare":
        return "token" if general["cloudflare_token_enc"] else ""
    if kind == "logstore":
        return general["loki_url"] and f"{general['loki_kind']} {general['loki_url']}"
    return general[URL_KEYS[kind]]


def load(db: Session) -> dict[str, Any]:
    row = db.get(Setting, SETTING)
    return dict(row.value) if row else {}


def store(db: Session, kind: str, target: str, results: list[dict[str, Any]]) -> None:
    value = {**load(db), kind: {"target": target, "results": results}}
    row = db.get(Setting, SETTING)
    if row is None:
        db.add(Setting(key=SETTING, value=value))
    else:
        row.value = value


def overview(app, db: Session) -> dict[str, Any]:
    general, saved = get_general(db), load(db)
    out = {}
    for kind in KINDS:
        target = configured(general, kind)
        last = saved.get(kind) or {}
        # Stand einer früheren Adresse zählt nicht
        results = last.get("results", []) if target and last.get("target") == target else []
        out[kind] = {"configured": bool(target), "results": results}
    if out["logstore"]["configured"]:
        live = _logstore_live(app, general["loki_kind"])
        if live:
            out["logstore"]["results"] = [live]
    return out


def _logstore_live(app, kind: str) -> dict[str, Any] | None:
    """Der Versand läuft ständig – sein letzter Erfolg oder Fehler ist aktueller als ein Test."""
    from tesseract import loki

    shipper = app.state.logs.loki
    name = loki.LABEL.get(kind, "Loki")
    if shipper.last_error:
        return Result(name, "bad", "Versand gestört", "„Verbindung testen“ zeigt den Grund").out()
    if shipper.last_push_at:
        return {**Result(name, "ok", "verbunden").out(), "at": shipper.last_push_at.isoformat()}
    return None
