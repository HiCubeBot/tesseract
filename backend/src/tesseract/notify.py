"""Phase 5: Benachrichtigungen per ntfy, Webhook und E-Mail.

Quelle ist das Audit-Log: Eine Hintergrundaufgabe liest neue Einträge, macht daraus Ereignisse
(z. B. `ip_banned` → „IP gesperrt“, Stufe Warnung) und verteilt sie nach den Regeln
Ereignis × Kanal. Gleiche Ereignisse werden pro Kanal gebündelt (höchstens eine Meldung pro
Zeitfenster, der Rest als Sammelmeldung), nachts kommen nur kritische sofort – der Rest wartet
bis zum Ende der Ruhezeit.
"""

import asyncio
import hashlib
import hmac
import json
import logging
import smtplib
import socket
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime
from email.message import EmailMessage
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract.db.models import AuditEntry, Setting
from tesseract.i18n import tr
from tesseract.secretbox import SecretBox

log = logging.getLogger("tesseract.notify")

LEVELS = ("info", "warn", "critical")
LEVEL_LABEL = {"info": "Info", "warn": "Warnung", "critical": "Kritisch"}
CHANNELS = ("ntfy", "email", "webhook")
SECRET_CONTEXT = "notify-secret"

# Ereignis → (Titel, Standard-Stufe, Audit-Aktionen)
EVENTS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "node_offline": ("Node offline", "critical", ("node_offline",)),
    "node_online": ("Node wieder online", "info", ("node_online",)),
    "host_down": ("Dienst nicht erreichbar", "critical", ("host_down",)),
    "host_up": ("Dienst wieder erreichbar", "info", ("host_up",)),
    "config_failed": ("Config nicht übertragen", "critical", ("config_apply_failed",)),
    "node_drift": ("Node lokal geändert", "warn", ("node_drift_detected",)),
    "ip_banned": ("IP automatisch gesperrt", "warn", ("ip_banned",)),
    "login_failed": ("Fehlgeschlagene Anmeldung", "warn", ("login_failed",)),
    "enrollment": ("Gerät möchte sich registrieren", "info", ("enrollment_requested",)),
    "node_join": ("Agent möchte beitreten", "info", ("node_join_requested",)),
    "code_wrong": ("Falscher Einladungscode", "warn", ("enrollment_code_wrong",)),
    "backup_failed": ("Sicherung fehlgeschlagen", "critical", ("backup_failed",)),
    "device_expiring": ("Gerätezertifikat läuft ab", "warn", ("device_expiring",)),
    "ca_expiring": ("Zwischenzertifikat läuft ab", "critical", ("ca_expiring",)),
    "node_cert_expiring": ("Node-Zertifikat läuft ab", "warn", ("node_cert_expiring",)),
    "custom_cert_expiring": ("Eigenes Zertifikat läuft ab", "warn", ("custom_cert_expiring",)),
    "node_update_done": ("Node aktualisiert", "info", ("node_update_done",)),
    "node_update_failed": ("Update eines Nodes fehlgeschlagen", "warn", ("node_update_failed",)),
    "node_outdated": ("Node veraltet", "warn", ("node_outdated",)),
    "maintenance_started": ("Wartung begonnen", "info", ("maintenance_started",)),
    "maintenance_ended": ("Wartung beendet", "info", ("maintenance_ended",)),
    "location_warning": ("Auffälliger Standortwechsel", "warn", ("location_warning",)),
    "device_suspended": ("Gerät vorläufig gesperrt", "critical", ("device_suspended",)),
}
# Ereignisse, die erst nach Einschalten (Kanal wählen) melden
OPTIONAL_EVENTS = {"maintenance_started", "maintenance_ended"}


def _default_rule(ev: str, level: str) -> dict[str, Any]:
    return {"level": level, "channels": [] if ev in OPTIONAL_EVENTS else ["ntfy"]}


ACTION_EVENT = {a: ev for ev, (_, _, actions) in EVENTS.items() for a in actions}

DEFAULTS: dict[str, Any] = {
    "ntfy": {"enabled": False, "url": "", "token_enc": ""},
    "email": {
        "enabled": False,
        "host": "",
        "port": 587,
        "security": "starttls",  # starttls | ssl | none
        "user": "",
        "password_enc": "",
        "sender": "",
        "to": [],
    },
    "webhook": {"enabled": False, "url": "", "secret_enc": ""},
    # Ereignis → Kanäle (leer = aus); Stufe pro Ereignis anpassbar
    "rules": {ev: _default_rule(ev, lvl) for ev, (_, lvl, _) in EVENTS.items()},
    "quiet": {"enabled": True, "start": 22, "end": 7, "timezone": "Europe/Berlin"},
    "bundle_minutes": 15,
    # Sprache der Meldungen: de | en
    "language": "de",
    # bis zu welchem Audit-Eintrag schon verarbeitet
    "cursor": 0,
}


def get_config(db: Session) -> dict[str, Any]:
    row = db.get(Setting, "notify")
    value = row.value if row else {}
    cfg = json.loads(json.dumps(DEFAULTS))
    for k, v in value.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    # neue Ereignisse späterer Versionen ergänzen
    for ev, (_, lvl, _) in EVENTS.items():
        cfg["rules"].setdefault(ev, _default_rule(ev, lvl))
    return cfg


def set_config(db: Session, value: dict[str, Any]) -> dict[str, Any]:
    cfg = {**get_config(db), **value}
    row = db.get(Setting, "notify")
    if row is None:
        db.add(Setting(key="notify", value=cfg))
    else:
        row.value = cfg
    return cfg


# ---------- Nachrichten ----------


@dataclass
class Message:
    event: str
    level: str
    title: str
    lines: list[str] = field(default_factory=list)
    at: float = field(default_factory=time.time)
    # Sprache der Meldung (Einstellung „Sprache der Benachrichtigungen“)
    lang: str = "de"

    @property
    def text(self) -> str:
        if len(self.lines) <= 1:
            return self.lines[0] if self.lines else self.title
        shown = self.lines[:10]
        more = len(self.lines) - len(shown)
        return "\n".join(shown + ([tr(self.lang, "… und {0} weitere", more)] if more else []))


def describe(e: AuditEntry, lang: str = "de") -> str:
    d = e.details or {}
    a = e.action

    def _(text: str, *args: object) -> str:
        return tr(lang, text, *args)

    if a == "ip_banned":
        why = (
            _("{0} WAF-Treffer auf {1}", d["hits"], d.get("host") or "?")
            if d.get("hits")
            else d.get("reason") or _("von Hand")
        )
        hours = d.get("hours", "?")
        dauer = _("dauerhaft") if hours == "dauerhaft" else _("{0} Std.", hours)
        return _("{0} gesperrt ({1}), {2}", e.target, why, dauer)
    if a == "node_offline":
        return _("{0}: kein Kontakt seit {1}", e.target, d.get("since", "?"))
    if a == "node_online":
        return _("{0} meldet sich wieder", e.target)
    if a == "host_down":
        error = d.get("error") or _("keine Verbindung")
        return _("{0}: Ziel antwortet nicht ({1})", e.target, error)
    if a == "host_up":
        return _("{0} ist wieder erreichbar", e.target)
    if a == "config_apply_failed":
        return f"{e.target}: {d.get('error') or _('Fehler')}"
    if a == "node_drift_detected":
        return _("Die laufende Config auf {0} weicht vom Controller ab", e.target)
    if a == "login_failed":
        return _("Benutzer „{0}“ von {1}", e.actor or "?", e.ip or "?")
    if a == "enrollment_requested":
        return _("{0} – im Controller freigeben", e.target)
    if a == "node_join_requested":
        return _("Node {0} ({1}) – Fingerabdruck vergleichen", e.target, d.get("hostname") or "?")
    if a in ("device_expiring", "ca_expiring", "node_cert_expiring", "custom_cert_expiring"):
        days = d.get("days", "?")
        hint = {
            "device_expiring": "Gerät unter Geräte verlängern",
            "ca_expiring": "Unter Zertifizierungsstelle auf ein neues wechseln",
            "node_cert_expiring": "Der Agent erneuert es selbst – meldet er sich noch?",
            "custom_cert_expiring": "Unter Zertifikate erneuern",
        }[a]
        return _("{0}: noch {1} Tage – {2}", e.target, days, _(hint))
    if a == "node_update_done":
        return _("{0} läuft jetzt mit Version {1}", e.target, d.get("version") or "?")
    if a == "node_update_failed":
        return _(
            "{0}: Update auf {1} fehlgeschlagen – {2}",
            e.target,
            d.get("to") or "?",
            d.get("error") or "?",
        )
    if a == "node_outdated":
        return _(
            "{0} hat Agent {1}, der Controller {2} – unter Nodes aktualisieren",
            e.target,
            d.get("version") or "?",
            d.get("controller") or "?",
        )
    if a == "maintenance_started":
        end = d.get("end")
        if end:
            return _("{0} ist in Wartung bis {1} UTC", e.target, str(end)[:16].replace("T", " "))
        return _("{0} ist in Wartung", e.target)
    if a == "maintenance_ended":
        return _("{0} ist wieder erreichbar (Wartung beendet)", e.target)
    if a == "location_warning":
        who = f"{e.target} ({d['device']})" if d.get("device") else e.target
        return _(
            "{0}: {1} – {2} von {3}",
            who,
            _(d.get("rule") or "?"),
            d.get("place") or "?",
            e.ip or "?",
        )
    if a == "device_suspended":
        return _("{0} vorläufig gesperrt – {1}", e.target, d.get("reason") or "?")
    if a == "backup_failed":
        return _("Sicherung fehlgeschlagen: {0}", d.get("error", "?"))
    if a == "enrollment_code_wrong":
        return _("Einladung für {0} von {1}", e.target, e.ip or "?")
    return f"{e.action} {e.target}".strip()


# ---------- Kanäle ----------


class NotifyError(ValueError):
    """Verständliche Fehlermeldung eines Kanals (statt der rohen HTTP-Ausnahme)."""


def ntfy_error(r: httpx.Response, url: str, with_auth: bool) -> str:
    """Antwort von ntfy → Meldung mit Hinweis, was zu tun ist."""
    topic = url.rstrip("/").rsplit("/", 1)[-1] or "?"
    detail = ""
    from_ntfy = False
    try:
        data = r.json()
        if isinstance(data, dict) and "code" in data:
            from_ntfy = True
            detail = str(data.get("error") or "")
    except ValueError:
        pass
    text = f"ntfy antwortet {r.status_code}" + (f" ({detail})" if detail else "")
    if not from_ntfy and r.status_code in (401, 403):
        return (
            f"{text} – die Antwort kommt nicht von ntfy, sondern von einem Proxy davor. Ist "
            "der ntfy-Host z. B. in Tesseract nur mit Zertifikat oder nur intern erreichbar?"
        )
    if r.status_code == 401:
        return f"{text} – Token bzw. Benutzer/Passwort fehlt oder ist falsch"
    if r.status_code == 403:
        if not with_auth:
            return (
                f"{text} – ntfy erlaubt hier kein anonymes Senden. Zugangstoken eintragen "
                f"(ntfy token add <benutzer>) und dem Benutzer Schreibrecht geben "
                f"(ntfy access <benutzer> {topic} rw)"
            )
        return (
            f"{text} – der Benutzer des Tokens darf nicht auf „{topic}“ senden: "
            f"ntfy access <benutzer> {topic} rw"
        )
    if r.status_code == 429:
        return f"{text} – zu viele Nachrichten, ntfy begrenzt gerade"
    return text


def smtp_error(e: Exception, c: dict[str, Any]) -> str:
    """Fehler beim Mailversand → Meldung mit Hinweis, was zu tun ist."""
    where = f"{c['host']}:{c['port']}"
    if isinstance(e, socket.gaierror):
        return f"Mailserver „{c['host']}“ nicht gefunden – Schreibweise und DNS prüfen"
    if isinstance(e, ssl.SSLCertVerificationError):
        return (
            f"Zertifikat von {where} ist nicht gültig ({e.verify_message}) – als Server den Namen "
            "eintragen, für den das Zertifikat ausgestellt ist"
        )
    if isinstance(e, ssl.SSLError):
        return (
            f"{where} spricht kein SSL/TLS von Anfang an – Verschlüsselung auf STARTTLS stellen "
            "(üblich mit Port 587)"
            if c["security"] == "ssl"
            else f"Verschlüsselung mit {where} fehlgeschlagen: {e}"
        )
    if isinstance(e, TimeoutError):
        return (
            f"{where} antwortet nicht (Zeitüberschreitung). Der Controller erreicht den Mailserver "
            "nicht: Server und Port prüfen, dann Firewall. Manche Anbieter sperren ausgehende "
            "Mail-Ports (25, 465, 587), und hinter dem Cloudflare-Proxy geht kein SMTP"
        )
    if isinstance(e, ConnectionRefusedError):
        return f"{where} lehnt die Verbindung ab – dort läuft kein Mailserver. Port prüfen"
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return (
            f"Anmeldung am Mailserver abgelehnt ({_smtp_text(e.smtp_code, e.smtp_error)}) – "
            "Benutzer und Passwort prüfen. Mit Zwei-Faktor-Anmeldung ist oft ein App-Passwort nötig"
        )
    if isinstance(e, smtplib.SMTPNotSupportedError):
        if "STARTTLS" in str(e):
            return (
                f"{where} bietet kein STARTTLS an – Verschlüsselung auf SSL/TLS stellen "
                "(üblich mit Port 465)"
            )
        return (
            f"{where} bietet keine Anmeldung an – Verschlüsselung prüfen oder Benutzer leer lassen"
        )
    if isinstance(e, smtplib.SMTPSenderRefused):
        return (
            f"Mailserver lehnt den Absender ab ({_smtp_text(e.smtp_code, e.smtp_error)}) – "
            "meist muss er zum Benutzerkonto passen"
        )
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        reasons = ", ".join(f"{to}: {_smtp_text(*r)}" for to, r in e.recipients.items())
        return f"Mailserver lehnt die Empfänger ab ({reasons})"
    if isinstance(e, smtplib.SMTPServerDisconnected) and "timed out" in str(e):
        hint = (
            " – der Port erwartet vermutlich SSL/TLS (üblich mit Port 465)"
            if c["security"] != "ssl"
            else ""
        )
        return f"{where} ist erreichbar, meldet sich aber nicht als Mailserver{hint}"
    return f"Mailversand über {where} fehlgeschlagen: {e}"


def _smtp_text(code: int, text: bytes | str) -> str:
    out = text.decode("utf-8", "replace") if isinstance(text, bytes) else str(text)
    return f"{code} {' '.join(out.split())}"[:200]


class Sender:
    """Verschickt eine Nachricht über einen Kanal. In Tests ersetzbar."""

    def __init__(self, box: SecretBox, transport: httpx.BaseTransport | None = None) -> None:
        self.box = box
        self.transport = transport
        # Einstellungen des Controllers: dann mit eigenem Client-Zertifikat (mTLS-Hosts)
        self.settings = None
        self.smtp_factory = smtplib.SMTP
        self.smtp_ssl_factory = smtplib.SMTP_SSL

    def _secret(self, enc: str) -> str:
        return self.box.decrypt(enc, SECRET_CONTEXT).decode() if enc else ""

    def send(self, channel: str, cfg: dict[str, Any], msg: Message) -> None:
        getattr(self, f"_{channel}")(cfg[channel], msg)

    def _http(self) -> httpx.Client:
        verify: Any = True
        if self.settings is not None and self.transport is None:
            from tesseract.controllercert import ssl_context

            verify = ssl_context(self.settings)
        return httpx.Client(timeout=15.0, transport=self.transport, verify=verify)

    def _ntfy(self, c: dict[str, Any], msg: Message) -> None:
        headers = {
            # ohne Content-Type blockiert die Coraza-WAF (CRS 920340) den Text, wenn ntfy
            # selbst hinter Tesseract läuft
            "Content-Type": "text/plain; charset=utf-8",
            # UTF-8 im Titel über RFC-2047-Kodierung (versteht ntfy)
            "Title": "=?UTF-8?B?" + _b64(f"Tesseract: {msg.title}") + "?=",
            "Priority": {"info": "3", "warn": "4", "critical": "5"}[msg.level],
            "Tags": {"info": "information_source", "warn": "warning", "critical": "rotating_light"}[
                msg.level
            ],
        }
        token = self._secret(c.get("token_enc", ""))
        auth = None
        if token and ":" in token and not token.startswith("tk_"):
            # Benutzer und Passwort statt Zugangstoken
            user, _, password = token.partition(":")
            auth = (user, password)
        elif token:
            headers["Authorization"] = f"Bearer {token}"
        with self._http() as h:
            r = h.post(c["url"], content=msg.text.encode(), headers=headers, auth=auth)
        if r.status_code >= 400:
            raise NotifyError(ntfy_error(r, c["url"], bool(token)))

    def _webhook(self, c: dict[str, Any], msg: Message) -> None:
        body = json.dumps(
            {
                "source": "tesseract",
                "event": msg.event,
                "level": msg.level,
                "title": msg.title,
                "message": msg.text,
                "items": msg.lines,
                "time": datetime.fromtimestamp(msg.at).astimezone().isoformat(),
            },
            ensure_ascii=False,
        ).encode()
        headers = {"Content-Type": "application/json"}
        secret = self._secret(c.get("secret_enc", ""))
        if secret:
            sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
            headers["X-Tesseract-Signature"] = f"sha256={sig}"
        with self._http() as h:
            r = h.post(c["url"], content=body, headers=headers)
        r.raise_for_status()

    def _email(self, c: dict[str, Any], msg: Message) -> None:
        try:
            self._smtp(c, msg)
        except OSError as e:  # auch alle smtplib-, TLS- und Netzfehler
            raise NotifyError(smtp_error(e, c)) from e

    def _smtp(self, c: dict[str, Any], msg: Message) -> None:
        m = EmailMessage()
        m["Subject"] = f"[Tesseract] {tr(msg.lang, LEVEL_LABEL[msg.level])}: {msg.title}"
        m["From"] = c["sender"] or c["user"]
        m["To"] = ", ".join(c["to"])
        m.set_content(msg.text + "\n\n– Tesseract")
        password = self._secret(c.get("password_enc", ""))
        ctx = ssl.create_default_context()
        if c["security"] == "ssl":
            server = self.smtp_ssl_factory(c["host"], int(c["port"]), timeout=20, context=ctx)
        else:
            server = self.smtp_factory(c["host"], int(c["port"]), timeout=20)
        with server as s:
            if c["security"] == "starttls":
                s.starttls(context=ctx)
            if c["user"]:
                s.login(c["user"], password)
            s.send_message(m)


def _b64(text: str) -> str:
    import base64

    return base64.b64encode(text.encode()).decode()


# ---------- Verteilen, Bündeln, Ruhezeit ----------


def in_quiet(cfg: dict[str, Any], now: datetime | None = None) -> bool:
    q = cfg["quiet"]
    if not q.get("enabled"):
        return False
    try:
        tz = ZoneInfo(q.get("timezone") or "Europe/Berlin")
    except Exception:  # pragma: no cover
        tz = ZoneInfo("UTC")
    hour = (now or datetime.now(tz)).astimezone(tz).hour
    start, end = int(q["start"]), int(q["end"])
    return (start <= hour or hour < end) if start > end else (start <= hour < end)


class Notifier:
    def __init__(self, sender: Sender, clock=time.time) -> None:
        self.sender = sender
        self.clock = clock
        # (Kanal, Ereignis) → letzte Sendung; wartende Nachrichten
        self.last_sent: dict[tuple[str, str], float] = {}
        self.pending: dict[tuple[str, str], Message] = {}
        self.errors: dict[str, str] = {}

    def collect(self, db: Session, cfg: dict[str, Any]) -> int:
        """Neue Audit-Einträge in wartende Nachrichten einsortieren."""
        cursor = int(cfg.get("cursor") or 0)
        if cursor == 0:
            # Erster Lauf: nicht die ganze Vergangenheit melden
            last = db.scalar(select(AuditEntry.id).order_by(AuditEntry.id.desc()).limit(1)) or 0
            set_config(db, {"cursor": last})
            db.commit()
            return 0
        entries = list(
            db.scalars(
                select(AuditEntry).where(AuditEntry.id > cursor).order_by(AuditEntry.id).limit(1000)
            )
        )
        if not entries:
            return 0
        n = 0
        lang = cfg.get("language") or "de"
        for e in entries:
            ev = ACTION_EVENT.get(e.action)
            if ev is None or (e.action == "ip_banned" and e.actor != "system"):
                continue  # eigene Sperren von Hand nicht melden
            rule = cfg["rules"].get(ev) or {}
            for ch in rule.get("channels", []):
                if ch not in CHANNELS or not cfg[ch].get("enabled"):
                    continue
                key = (ch, ev)
                msg = self.pending.get(key)
                if msg is None:
                    msg = self.pending[key] = Message(
                        ev,
                        rule.get("level", "info"),
                        tr(lang, EVENTS[ev][0]),
                        at=self.clock(),
                        lang=lang,
                    )
                msg.lines.append(describe(e, lang))
                n += 1
        set_config(db, {"cursor": entries[-1].id})
        db.commit()
        return n

    def due(self, cfg: dict[str, Any], now: float | None = None) -> list[tuple[str, Message]]:
        """Was jetzt raus darf: Bündelfenster abgelaufen und keine Ruhezeit (außer kritisch)."""
        now = self.clock() if now is None else now
        window = max(0, int(cfg.get("bundle_minutes") or 0)) * 60
        quiet = in_quiet(cfg)
        out = []
        for key, msg in list(self.pending.items()):
            ch, ev = key
            if quiet and msg.level != "critical":
                continue
            if now - self.last_sent.get(key, 0.0) < window and msg.level != "critical":
                continue
            out.append((ch, msg))
            del self.pending[key]
            self.last_sent[key] = now
        return out

    def flush(self, cfg: dict[str, Any]) -> int:
        sent = 0
        for ch, msg in self.due(cfg):
            try:
                self.sender.send(ch, cfg, msg)
                self.errors.pop(ch, None)
                sent += 1
            except Exception as e:  # noqa: BLE001 – jeder Kanalfehler wird gemeldet, nicht geworfen
                self.errors[ch] = str(e)[:300]
                log.warning("Benachrichtigung über %s fehlgeschlagen: %s", ch, e)
        return sent


async def watch(database, notifier: Notifier, interval: float = 10.0) -> None:
    from tesseract.audit import seal

    while True:
        try:
            with database.sessionmaker() as db:
                seal(db)
                cfg = get_config(db)
                notifier.collect(db, cfg)
                await asyncio.to_thread(notifier.flush, cfg)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover – die Schleife darf nie sterben
            log.exception("Benachrichtigungen: Fehler")
        await asyncio.sleep(interval)
