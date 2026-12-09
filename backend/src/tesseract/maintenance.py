"""Wartungsmodus pro Host (#48): Wartungsseite, Zeitplan, Ausnahmen.

- Pro Host höchstens eine Wartung (`Host.maintenance`, JSON): sofort oder geplant (Start/Ende),
  für den ganzen Host oder nur einzelne Pfade (z. B. `/admin/*`).
- Caddy beantwortet Anfragen dann selbst mit `503` + `Retry-After` und der Wartungsseite –
  vor IP-Filter, Zertifikat, WAF und Dienst. Ausnahmen: Netze (IP-Listen, interne Netze),
  freigegebene Geräte (mTLS) und Pfade.
- Ob eine Wartung gerade gilt, steht in `Host.maintenance_active`. Nur `tick()` (und das
  sofortige Starten/Beenden über die API) ändert es – so bleibt die Config für Caddy
  unabhängig von der Uhrzeit und Agent-Nodes bekommen Beginn und Ende mit der Config.
- Wartungsseiten: Vorlagen zentral (`MaintenanceTemplate`) oder eine eigene Seite je Host.
  Einfach (Titel, Text in Markdown, Logo, Farbe, hell/dunkel, Countdown, Neuladen, Link zur
  Statusseite) oder als Experte eigenes HTML/CSS. Dateien werden als data:-URI in die Seite
  eingebettet – keine externen Abhängigkeiten, alles geht mit der Config an die Nodes.
- Strenge CSP: kein fremdes Skript, keine externen Inhalte; nur das eigene Countdown-Skript
  (per Hash erlaubt).
"""

import asyncio
import base64
import hashlib
import html
import logging
import re
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract import audit
from tesseract.caddy.config import MaintenanceSpec
from tesseract.db.models import Host, MaintenanceTemplate, Node, Setting, utcnow

log = logging.getLogger("tesseract.maintenance")

# fertige Seite (mit eingebetteten Dateien) – geht mit jeder Config an die Nodes
MAX_PAGE_BYTES = 1_000_000
INTERVAL = 20.0
# Retry-After ohne bekanntes Ende
RETRY_DEFAULT = 600
MODES = ("simple", "html")
THEMES = ("auto", "light", "dark")
PLACEHOLDERS = ("host", "ende", "grund", "kontakt", "status")

COUNTDOWN_SCRIPT = (
    "(function(){var e=document.querySelectorAll('[data-ende]');function t(){var n=Date.now();"
    "e.forEach(function(x){var s=Math.max(0,Math.round((Date.parse(x.dataset.ende)-n)/1e3)),"
    "h=Math.floor(s/3600),m=Math.floor(s%3600/60),r=s%60;x.textContent=(h?h+':':'')+"
    "(h&&m<10?'0':'')+m+':'+(r<10?'0':'')+r;if(!s&&x.dataset.reload)location.reload()})}"
    "t();setInterval(t,1e3)})();"
)
COUNTDOWN_HASH = base64.b64encode(hashlib.sha256(COUNTDOWN_SCRIPT.encode()).digest()).decode()
CSP = (
    "default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:; "
    f"media-src data:; script-src 'sha256-{COUNTDOWN_HASH}'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)

DEFAULT_PAGE: dict[str, Any] = {
    "mode": "simple",
    "title": "Wartungsarbeiten",
    "text": "{{host}} wird gerade gewartet und ist bald wieder da.",
    "title_en": "",
    "text_en": "",
    "logo": "",
    "color": "#4f7cff",
    "theme": "auto",
    "countdown": True,
    "reload": 60,
    "status_link": True,
    "html": "",
    "files": [],
}

DEFAULT_TEMPLATES: list[tuple[str, dict[str, Any]]] = [
    (
        "Standard",
        {
            **DEFAULT_PAGE,
            "title_en": "Maintenance",
            "text_en": "{{host}} is being serviced and will be back soon.",
        },
    ),
    (
        "Geplante Wartung",
        {
            **DEFAULT_PAGE,
            "title": "Geplante Wartung",
            "text": (
                "Wir arbeiten an **{{host}}**.\n\nVoraussichtlich wieder erreichbar: "
                "**{{ende}}**\n\n{{grund}}\n\nFragen? {{kontakt}}"
            ),
            "title_en": "Scheduled maintenance",
            "text_en": (
                "We are working on **{{host}}**.\n\nExpected back: **{{ende}}**\n\n{{grund}}\n\n"
                "Questions? {{kontakt}}"
            ),
        },
    ),
    (
        "Umzug",
        {
            **DEFAULT_PAGE,
            "title": "Wir ziehen um",
            "text": (
                "{{host}} zieht gerade auf einen neuen Server um. Das dauert nicht lange.\n\n"
                "{{grund}}"
            ),
            "title_en": "We are moving",
            "text_en": "{{host}} is moving to a new server. This won't take long.\n\n{{grund}}",
            "color": "#2f9e6e",
        },
    ),
]


# ---------- Seite ----------

PAGE_CSS = """body{margin:0;min-height:100vh;display:grid;place-items:center;
font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;
background:light-dark(#f5f6f8,#14171d);color:light-dark(#1d2330,#e6e9ef)}
main{max-width:560px;margin:24px;padding:36px 32px;border-radius:16px;
background:light-dark(#fff,#1c2029);border-top:4px solid var(--accent);
box-shadow:0 10px 30px light-dark(rgba(20,30,50,.08),rgba(0,0,0,.35))}
h1{margin:0 0 14px;font-size:26px;letter-spacing:-.01em}
h2,h3,h4{margin:18px 0 8px}
p,ul,ol{margin:0 0 12px}
a{color:var(--accent)}
code{font-family:ui-monospace,monospace;font-size:.92em}
.logo{max-height:56px;max-width:220px;margin-bottom:18px;display:block}
.count{font-variant-numeric:tabular-nums;color:light-dark(#596173,#9aa3b5)}
.countdown{font-weight:600;color:var(--accent)}
"""


def _inline(text: str) -> str:
    """Markdown in einer Zeile (Text ist bereits HTML-escaped): **fett**, *kursiv*, `code`,
    [Link](https://…) – nur http(s) und mailto."""
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)

    def link(m: re.Match[str]) -> str:
        label, url = m.group(1), m.group(2)
        if not re.match(r"(?i)^(https?://|mailto:)", html.unescape(url)):
            return m.group(0)
        return f'<a href="{url}" rel="noopener">{label}</a>'

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, text)


def markdown(source: str) -> str:
    """Kleines, sicheres Markdown: Absätze, Überschriften (#, ##), Listen (- / 1.), Zeilen-
    umbrüche, **fett**, *kursiv*, `code`, Links. Alles andere wird als Text ausgegeben."""
    out: list[str] = []
    for block in re.split(r"\n\s*\n", source.replace("\r\n", "\n").strip()):
        lines = [ln.rstrip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        esc = [html.escape(ln, quote=True) for ln in lines]
        if all(re.match(r"^\s*[-*] ", ln) for ln in lines):
            items = "".join(f"<li>{_inline(re.sub(r'^\s*[-*] ', '', e))}</li>" for e in esc)
            out.append(f"<ul>{items}</ul>")
        elif all(re.match(r"^\s*\d+\. ", ln) for ln in lines):
            items = "".join(f"<li>{_inline(re.sub(r'^\s*\d+\. ', '', e))}</li>" for e in esc)
            out.append(f"<ol>{items}</ol>")
        elif len(lines) == 1 and re.match(r"^#{1,3} ", lines[0]):
            level = min(3, len(lines[0]) - len(lines[0].lstrip("#"))) + 1
            out.append(f"<h{level}>{_inline(esc[0].lstrip('#').strip())}</h{level}>")
        else:
            out.append(f"<p>{'<br>'.join(_inline(e) for e in esc)}</p>")
    return "\n".join(out)


def _format_end(end: datetime | None, lang: str) -> str:
    if end is None:
        return "bald" if lang == "de" else "soon"
    # UTC – die Seite kennt die Zeitzone des Besuchers nicht; der Countdown rechnet lokal
    if lang == "de":
        return end.strftime("%d.%m.%Y, %H:%M UTC")
    return end.strftime("%Y-%m-%d %H:%M UTC")


def context(
    host: str,
    end: datetime | None = None,
    reason: str = "",
    contact: str = "",
    status_url: str = "",
) -> dict[str, Any]:
    return {"host": host, "end": end, "reason": reason, "contact": contact, "status": status_url}


def _values(ctx: dict[str, Any], lang: str) -> dict[str, str]:
    return {
        "host": ctx["host"],
        "ende": _format_end(ctx.get("end"), lang),
        "grund": ctx.get("reason") or "",
        "kontakt": ctx.get("contact") or "",
        "status": ctx.get("status") or "",
    }


def _fill(text: str, values: dict[str, str], escape: bool) -> str:
    def rep(m: re.Match[str]) -> str:
        v = values.get(m.group(1).lower())
        if v is None:
            return m.group(0)
        return html.escape(v, quote=True) if escape else v

    return re.sub(r"\{\{\s*([a-zA-Z]+)\s*\}\}", rep, text)


def _countdown_span(end: datetime | None, reload: bool) -> str:
    if end is None:
        return ""
    attr = ' data-reload="1"' if reload else ""
    stamp = end.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f'<span class="countdown" data-ende="{stamp}"{attr}></span>'


def _files(page: dict[str, Any]) -> dict[str, str]:
    """Hochgeladene Dateien → data:-URIs (Name → URI)."""
    out = {}
    for f in page.get("files") or []:
        mime = f.get("type") or "application/octet-stream"
        out[str(f.get("name", ""))] = f"data:{mime};base64,{f.get('data', '')}"
    return out


def _simple(page: dict[str, Any], ctx: dict[str, Any], lang: str) -> str:
    values = _values(ctx, lang)
    en = lang == "en"
    title = (page.get("title_en") if en else "") or page.get("title") or ""
    text = (page.get("text_en") if en else "") or page.get("text") or ""
    # erst Markdown (escaped), dann Platzhalter (ebenfalls escaped) – so kann ein Grund
    # kein HTML einschleusen
    body = _fill(markdown(text), values, escape=True)
    title_html = _fill(html.escape(title), values, escape=True)
    color = page.get("color") or "#4f7cff"
    if not re.fullmatch(r"#[0-9a-fA-F]{3,8}", color):
        color = "#4f7cff"
    theme = page.get("theme") if page.get("theme") in THEMES else "auto"
    scheme = {"auto": "light dark", "light": "light", "dark": "dark"}[theme]
    end = ctx.get("end")
    logo = page.get("logo") or ""
    logo_html = (
        f'<img class="logo" src="{html.escape(logo, quote=True)}" alt="">'
        if logo.startswith("data:image/")
        else ""
    )
    extra = []
    if page.get("countdown") and end is not None:
        label = "Noch etwa" if lang == "de" else "About"
        span = _countdown_span(end, bool(page.get("reload")))
        extra.append(f'<p class="count">{label} {span}</p>')
    if page.get("status_link") and ctx.get("status"):
        label = "Status aller Dienste" if lang == "de" else "Status of all services"
        extra.append(
            f'<p><a href="{html.escape(ctx["status"], quote=True)}" rel="noopener">{label}</a></p>'
        )
    refresh = int(page.get("reload") or 0)
    meta_refresh = (
        f'<meta http-equiv="refresh" content="{max(15, min(refresh, 3600))}">' if refresh else ""
    )
    script = f"<script>{COUNTDOWN_SCRIPT}</script>" if "data-ende" in "".join(extra) else ""
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta name="color-scheme" content="{scheme}">
{meta_refresh}
<title>{title_html}</title>
<style>
:root{{--accent:{color};color-scheme:{scheme}}}
{PAGE_CSS}</style>
</head>
<body>
<main>
{logo_html}
<h1>{title_html}</h1>
{body}
{"".join(extra)}
</main>
{script}
</body>
</html>
"""


def _expert(page: dict[str, Any], ctx: dict[str, Any], lang: str) -> str:
    values = _values(ctx, lang)
    files = _files(page)
    source = page.get("html") or ""

    def file_ref(m: re.Match[str]) -> str:
        return files.get(m.group(1).strip(), "")

    # {{datei:logo.png}} → data:-URI
    source = re.sub(r"\{\{\s*datei:([^}]+)\}\}", file_ref, source)
    # {{countdown}} → laufender Countdown bis zum Ende
    reload = bool(page.get("reload"))
    has_countdown = re.search(r"\{\{\s*countdown\s*\}\}", source) is not None
    source = re.sub(r"\{\{\s*countdown\s*\}\}", _countdown_span(ctx.get("end"), reload), source)
    source = _fill(source, values, escape=True)
    if has_countdown and ctx.get("end") is not None:
        script = f"<script>{COUNTDOWN_SCRIPT}</script>"
        source = (
            source.replace("</body>", script + "</body>", 1)
            if "</body>" in source
            else source + script
        )
    return source


def render(page: dict[str, Any], ctx: dict[str, Any], lang: str = "de") -> str:
    if page.get("mode") == "html":
        return _expert(page, ctx, lang)
    return _simple(page, ctx, lang)


def with_csp_meta(page_html: str) -> str:
    """Für die Vorschau (iframe ohne eigene Header): dieselbe CSP als <meta> voranstellen –
    so blockiert der Browser dort dasselbe wie später auf dem Host."""
    policy = "; ".join(p for p in CSP.split("; ") if not p.startswith("frame-ancestors"))
    meta = f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
    m = re.search(r"<head[^>]*>", page_html, re.IGNORECASE)
    if m:
        return page_html[: m.end()] + meta + page_html[m.end() :]
    return meta + page_html


def has_english(page: dict[str, Any]) -> bool:
    return page.get("mode") != "html" and bool(page.get("title_en") or page.get("text_en"))


def check_page(page: dict[str, Any]) -> str | None:
    """Fehlermeldung oder None. Grenze gilt für die fertige Seite (Dateien eingebettet)."""
    if page.get("mode") not in MODES:
        return "Unbekannte Art der Seite"
    size = len(render(page, context("beispiel.de", utcnow() + timedelta(hours=1))).encode())
    if has_english(page):
        size += len(render(page, context("beispiel.de"), "en").encode())
    if size > MAX_PAGE_BYTES:
        return f"Seite zu groß ({size // 1024} KB, höchstens {MAX_PAGE_BYTES // 1024} KB)"
    return None


# ---------- Zeitplan ----------


def _dt(value: Any) -> datetime | None:
    """Zeitpunkt aus dem Plan (ISO, UTC) – immer mit Zeitzone UTC."""
    if not value:
        return None
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def start_of(m: dict[str, Any]) -> datetime | None:
    return _dt(m.get("start"))


def end_of(m: dict[str, Any]) -> datetime | None:
    return _dt(m.get("end"))


def due(m: dict[str, Any] | None, now: datetime) -> bool:
    """Soll diese Wartung jetzt gelten?"""
    if not m:
        return False
    start, end = start_of(m), end_of(m)
    return (start is None or start <= now) and (end is None or now < end)


def retry_after(m: dict[str, Any]) -> str:
    """Bekanntes Ende als HTTP-Datum (gilt unabhängig davon, wann Caddy antwortet)."""
    end = end_of(m)
    if end is None:
        return str(RETRY_DEFAULT)
    return format_datetime(end, usegmt=True)


SEEDED = "maintenance_templates_seeded"


def ensure_templates(db: Session) -> None:
    """Standard-Vorlagen einmal anlegen (gelöschte kommen nicht wieder)."""
    if db.get(Setting, SEEDED) is not None:
        return
    if db.scalar(select(MaintenanceTemplate.id).limit(1)) is None:
        for name, page in DEFAULT_TEMPLATES:
            db.add(MaintenanceTemplate(name=name, page=dict(page)))
    db.add(Setting(key=SEEDED, value=True))
    db.flush()


def page_for(db: Session, m: dict[str, Any]) -> dict[str, Any]:
    """Die Seite einer Wartung: eigene Seite, sonst Vorlage, sonst Standard."""
    if m.get("page"):
        return {**DEFAULT_PAGE, **m["page"]}
    tid = m.get("template_id")
    tpl = db.get(MaintenanceTemplate, tid) if tid else None
    if tpl is None:
        tpl = db.scalar(select(MaintenanceTemplate).order_by(MaintenanceTemplate.id))
    return {**DEFAULT_PAGE, **(tpl.page if tpl else {})}


def set_active(db: Session, host: Host, active: bool, actor: str) -> None:
    host.maintenance_active = active
    m = host.maintenance or {}
    audit.record(
        db,
        actor=actor,
        action="maintenance_started" if active else "maintenance_ended",
        target=host.domain,
        details={
            k: v
            for k, v in {
                "end": m.get("end"),
                "reason": m.get("reason") or None,
                "paths": m.get("paths") or None,
            }.items()
            if v
        },
    )


def tick(db: Session, now: datetime | None = None) -> set[int]:
    """Beginn und Ende geplanter Wartungen umsetzen. Rückgabe: betroffene Node-IDs
    (Commit und Übertragen macht der Aufrufer)."""
    now = now or utcnow()
    nodes: set[int] = set()
    hosts = db.scalars(
        select(Host).where((Host.maintenance.is_not(None)) | (Host.maintenance_active.is_(True)))
    )
    for h in hosts:
        m = h.maintenance
        want = due(m, now)
        if want != h.maintenance_active:
            set_active(db, h, want, "Zeitplan")
            nodes.add(h.node_id)
        end = end_of(m) if m else None
        if m and end is not None and now >= end:
            # vorbei: Plan löschen
            h.maintenance = None
    return nodes


def caddy_spec(
    db: Session,
    host: Host,
    *,
    internal_networks: list[str] | tuple[str, ...],
    host_devices: list[str],
    admin_devices: list[str],
    status_url: str = "",
) -> MaintenanceSpec | None:
    """Die Wartung eines Hosts für die Caddy-Config (None = keine aktive Wartung)."""
    from tesseract.services import resolve_ranges

    m = host.maintenance
    if not host.maintenance_active or not m:
        return None
    page = page_for(db, m)
    ctx = context(
        host.domain,
        end_of(m),
        m.get("reason") or "",
        m.get("contact") or "",
        status_url if page.get("status_link") else "",
    )
    ranges = resolve_ranges(db, [], m.get("exempt_list_ids") or [])
    if m.get("exempt_internal"):
        ranges += list(internal_networks)
    fingerprints: list[str] = []
    if m.get("exempt_host_devices"):
        fingerprints += host_devices
    if m.get("exempt_admin_devices"):
        fingerprints += admin_devices
    return MaintenanceSpec(
        body=render(page, ctx, "de"),
        body_en=render(page, ctx, "en") if has_english(page) else "",
        retry_after=retry_after(m),
        csp=CSP,
        paths=tuple(m.get("paths") or ()),
        exempt_paths=tuple(m.get("exempt_paths") or ()),
        exempt_ranges=tuple(dict.fromkeys(ranges)),
        exempt_fingerprints=tuple(dict.fromkeys(fingerprints)),
    )


async def watch(app, interval: float = INTERVAL) -> None:
    from tesseract.services import apply_node

    settings = app.state.settings
    while True:
        try:
            with app.state.db.sessionmaker() as db:
                nodes = tick(db)
                db.commit()
                for nid in sorted(nodes):
                    node = db.get(Node, nid)
                    if node is None:
                        continue
                    err = await asyncio.to_thread(
                        apply_node, db, node, settings, app.state.caddy_transport
                    )
                    if err:
                        log.warning("Wartung: %s nicht übertragen: %s", node.name, err)
                db.commit()
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover – die Schleife darf nie sterben
            log.exception("Wartung: Fehler im Zeitplan")
        await asyncio.sleep(interval)
