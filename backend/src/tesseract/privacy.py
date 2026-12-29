"""Datenschutz (#72): Fristen, gekürzte IP-Adressen, Auskunft und Löschen je Person.

Alles ist ab Werk aus und verhält sich dann wie vorher. Kein Ersatz für eine Rechtsberatung – ob
der Betrieb die DSGVO einhält, hängt nicht nur von der Software ab.

- IP-Adressen werden erst nach `privacy_ip_days` gekürzt (IPv4 /24, IPv6 /48): Auto-Sperre, WAF
  und Anmelde-Bremse brauchen kurzzeitig die volle Adresse.
- „Verschiedene Adressen“ insgesamt zählt per HMAC mit monatlich wechselndem Schlüssel. Zum
  Monatswechsel bleiben nur die Anzahl und kein Schlüssel. Ein einfacher Hash ließe sich bei IPv4
  durch Ausprobieren umkehren.
- Audit-Log: siehe tesseract.audit (Kontrollpunkt).
"""

import csv
import hashlib
import hmac
import io
import ipaddress
import json
import re
import secrets
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import Session

from tesseract import audit
from tesseract.db.models import (
    Admin,
    AdminSession,
    AuditEntry,
    Ban,
    Device,
    Enrollment,
    Host,
    HostGrant,
    HostLoginSession,
    HostVersion,
    Invite,
    Location,
    LocationAlert,
    LocationKnown,
    LogEntry,
    Node,
    Person,
    PersonLoginSession,
    Setting,
    VisitorIp,
    utcnow,
)
from tesseract.services import get_general, set_general

# Name in der Oberfläche → Schlüssel der Einstellungen
KEYS = {
    "logs_days": "logs_days",
    "logfile_days": "privacy_logfile_days",
    "ip_days": "privacy_ip_days",
    "query": "privacy_query",
    "visitors": "privacy_visitors",
    "audit_days": "privacy_audit_days",
    "external_short_ip": "privacy_external_short_ip",
    "locations": "locations_enabled",
}
RECOMMENDED: dict[str, Any] = {
    "logs_days": 14,
    "logfile_days": 14,
    "ip_days": 7,
    "query": "mask",
    "visitors": "hmac",
    "audit_days": 180,
    "external_short_ip": True,
    "locations": False,
}
BACKUP_KEEP = 30
STATE = "privacy_state"
VISITORS = "privacy_visitors"
CONFIRMED = "privacy_confirmed"
# von Hand bestätigt, mit Datum und Notiz
CONFIRMABLE = ("policy", "informed", "contracts", "records", "locations", "external_days")


# ---------- Kürzen ----------


def shorten(ip: str | None) -> str | None:
    """203.0.113.57 → 203.0.113.0 · 2001:db8:1:2::3 → 2001:db8:1:: (sonst unverändert)"""
    if not ip:
        return ip
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6 and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    net = ipaddress.ip_network((addr, 24 if addr.version == 4 else 48), strict=False)
    return str(net.network_address)


def clean_uri(uri: str, mode: str) -> str:
    """„mask“: /suche?q=*** · „remove“: /suche"""
    if mode == "keep" or not uri or "?" not in uri:
        return uri
    path, _, query = uri.partition("?")
    if mode == "remove":
        return path
    parts = [f"{p.partition('=')[0]}=***" if "=" in p else "***" for p in query.split("&") if p]
    return f"{path}?{'&'.join(parts)}"[:2048]


class Policy:
    """Was beim Einlesen der Logs gilt."""

    def __init__(self, g: dict[str, Any]) -> None:
        self.query = g["privacy_query"]
        self.external = g["privacy_external_short_ip"]
        days = int(g["privacy_ip_days"])
        self.cutoff = utcnow() - timedelta(days=days) if days > 0 else None

    def entry(self, uri: str, ip: str, ts: datetime) -> tuple[str, str, str]:
        """(URI, IP für die eigene Datenbank, IP für den externen Speicher)"""
        # von einem Agent spät nachgeliefert: die Frist ist schon um
        own = shorten(ip) if self.cutoff and ts < self.cutoff else ip
        return clean_uri(uri, self.query), own, shorten(ip) if self.external else own


def _functions(db: Session) -> None:
    """`shorten` und `clean_uri` in SQL – ein UPDATE statt einer Abfrage je Adresse."""
    con = db.connection().connection.driver_connection
    con.create_function("tesseract_ip", 1, shorten, deterministic=True)
    con.create_function("tesseract_uri", 2, clean_uri, deterministic=True)


def _overwrite(db: Session) -> None:
    """Gelöschtes in der Datenbankdatei überschreiben statt nur als frei zu markieren."""
    db.execute(text("PRAGMA secure_delete = ON"))


def _setting(db: Session, key: str) -> dict[str, Any]:
    row = db.get(Setting, key)
    return dict(row.value) if row else {}


def _set(db: Session, key: str, value: dict[str, Any]) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value


def _short_ips(db: Session, days: int, now: datetime) -> int:
    """Adressen kürzen, die älter als `days` Tage sind. Anzahl geänderter Log-Einträge."""
    from tesseract.rollup import STATE_KEY

    _functions(db)
    cutoff = now - timedelta(days=days)
    n = 0
    # Logs erst, wenn ihr Tag verdichtet ist – sonst stimmt die Zahl der Besucher nicht.
    # Schon bearbeitete Zeiträume überspringen; Nachzügler kürzt das Einlesen.
    done = _setting(db, STATE_KEY).get("until")
    state = _setting(db, STATE)
    if done:
        end = min(
            cutoff,
            datetime.combine(
                date.fromisoformat(done) + timedelta(days=1), datetime.min.time(), cutoff.tzinfo
            ),
        )
        start = datetime.fromisoformat(state["ips_until"]) if state.get("ips_until") else None
        if start is None or end > start:
            short = func.tesseract_ip(LogEntry.ip)
            where = [LogEntry.ts < end, LogEntry.ip != short]
            if start is not None:
                where.append(LogEntry.ts >= start)
            n = _update(db, LogEntry, where, {"ip": short})
            _set(db, STATE, {**state, "ips_until": end.isoformat()})
    # die Orte eines Fundes enthalten die Adressen noch einmal
    for a in db.scalars(select(LocationAlert).where(LocationAlert.created_at < cutoff)):
        details = {
            k: {**v, "ip": shorten(v["ip"])} if isinstance(v, dict) and v.get("ip") else v
            for k, v in (a.details or {}).items()
        }
        if details != a.details:
            a.details = details
    for model, when in (
        (Location, Location.last_seen < cutoff),
        (LocationAlert, LocationAlert.created_at < cutoff),
        (Enrollment, Enrollment.created_at < cutoff),
        (HostLoginSession, HostLoginSession.created_at < cutoff),
        (PersonLoginSession, PersonLoginSession.created_at < cutoff),
        (AdminSession, AdminSession.created_at < cutoff),
        # aktive Sperren brauchen die volle Adresse
        (
            Ban,
            or_(
                Ban.lifted_at < cutoff,
                Ban.expires_at < cutoff,
            ),
        ),
    ):
        short = func.tesseract_ip(model.ip)
        _update(db, model, [when, model.ip != short], {"ip": short})
    return n


def _update(db: Session, model, where: list, values: dict[str, Any]) -> int:
    from sqlalchemy import update

    return (
        db.execute(
            update(model)
            .where(*where)
            .values(**values)
            .execution_options(synchronize_session=False)
        ).rowcount
        or 0
    )


# ---------- Besucher zählen ----------


def _visitor_state(db: Session, now: datetime) -> dict[str, Any]:
    """Schlüssel des Monats. Neuer Monat: gezählte Kennungen zusammenfassen, Schlüssel weg."""
    state = _setting(db, VISITORS)
    period = now.strftime("%Y-%m")
    if state.get("period") != period:
        res = db.execute(delete(VisitorIp).where(VisitorIp.ip.like("h:%")))
        state = {
            "period": period,
            "key": secrets.token_hex(32),
            "base": state.get("base", 0) + (res.rowcount or 0),
        }
        _set(db, VISITORS, state)
        db.flush()
    return state


def _visitor_id(key: str, ip: str) -> str:
    mac = hmac.new(bytes.fromhex(key), ip.encode(), hashlib.sha256).hexdigest()
    return f"h:{mac[:40]}"


def visitor_ids(db: Session, ips: set[str]) -> set[str]:
    """Womit die Besucher eines Tages gespeichert werden: Adresse oder Kennung."""
    if get_general(db)["privacy_visitors"] != "hmac":
        return ips
    key = _visitor_state(db, utcnow())["key"]
    return {_visitor_id(key, ip) for ip in ips}


def visitor_total(db: Session) -> int:
    rows = db.scalar(select(func.count()).select_from(VisitorIp)) or 0
    return rows + _setting(db, VISITORS).get("base", 0)


def _plain_visitors(db: Session) -> int:
    return (
        db.scalar(select(func.count()).select_from(VisitorIp).where(VisitorIp.ip.not_like("h:%")))
        or 0
    )


def _convert_visitors(db: Session, now: datetime) -> int:
    """Vorhandene Adressen: aus diesem Monat als Kennung weiterführen, ältere nur noch zählen."""
    state = _visitor_state(db, now)
    rows = db.scalars(select(VisitorIp).where(VisitorIp.ip.not_like("h:%"))).all()
    if not rows:
        return 0
    known = set(db.scalars(select(VisitorIp.ip).where(VisitorIp.ip.like("h:%"))))
    base = state["base"]
    for v in rows:
        if v.last_day[:7] == state["period"]:
            vid = _visitor_id(state["key"], v.ip)
            if vid not in known:
                db.add(VisitorIp(ip=vid, first_day=v.first_day, last_day=v.last_day))
        else:
            base += 1
        db.delete(v)
    _set(db, VISITORS, {**state, "base": base})
    return len(rows)


# ---------- Fristen laufend anwenden ----------


def enforce(db: Session, g: dict[str, Any], now: datetime | None = None) -> None:
    """Läuft mit dem Aufräumen der Logs. Committet."""
    now = now or utcnow()
    if g["privacy_ip_days"] > 0:
        _short_ips(db, int(g["privacy_ip_days"]), now)
    if g["privacy_visitors"] == "hmac":
        _visitor_state(db, now)
    db.commit()
    if g["privacy_audit_days"] > 0:
        audit.prune(db, now - timedelta(days=int(g["privacy_audit_days"])))


# ---------- Einstellungen: Stand, Vorschau, Anwenden ----------


def current(g: dict[str, Any]) -> dict[str, Any]:
    return {k: g[key] for k, key in KEYS.items()}


def met(key: str, value: Any) -> bool:
    """Mindestens so sparsam wie empfohlen?"""
    want = RECOMMENDED[key]
    if key == "query":
        return value in ("mask", "remove")
    if isinstance(want, bool) or not isinstance(want, int):
        return value == want
    return 0 < value <= want


def locked(settings) -> list[str]:
    env = settings.env_overrides()
    return [k for k, key in KEYS.items() if key in env]


def recommended(g: dict[str, Any], confirmed: dict[str, Any]) -> dict[str, Any]:
    """Offene Punkte mit ihrem empfohlenen Wert."""
    out = {}
    for k, v in current(g).items():
        if met(k, v) or (k == "external_short_ip" and not g["loki_url"]):
            continue
        if k == "locations" and "locations" in confirmed:
            continue
        out[k] = RECOMMENDED[k]
    return out


def preview(db: Session, changes: dict[str, Any], now: datetime | None = None) -> list[dict]:
    """Je Änderung: alter und neuer Wert, was dabei unwiderruflich gelöscht oder gekürzt wird."""
    now = now or utcnow()
    before = current(get_general(db))
    out = []
    for key, value in changes.items():
        if before[key] == value:
            continue
        effect, count = "", 0
        if key == "logs_days":
            effect = "delete"
            count = _count(db, LogEntry.ts < now - timedelta(days=value))
        elif key == "ip_days" and value:
            effect = "shorten"
            _functions(db)
            count = _count(
                db,
                LogEntry.ts < now - timedelta(days=value),
                LogEntry.ip != func.tesseract_ip(LogEntry.ip),
            )
        elif key == "query" and value != "keep":
            effect = "shorten"
            _functions(db)
            count = _count(
                db,
                LogEntry.uri.like("%?%"),
                LogEntry.uri != func.tesseract_uri(LogEntry.uri, value),
            )
        elif key == "visitors" and value == "hmac":
            effect, count = "shorten", _plain_visitors(db)
        elif key == "audit_days" and value:
            effect = "delete"
            count = audit.count_expired(db, now - timedelta(days=value))
        elif key == "locations" and not value:
            effect = "delete"
            count = sum(
                db.scalar(select(func.count()).select_from(m)) or 0
                for m in (Location, LocationAlert, LocationKnown)
            )
        out.append({"key": key, "from": before[key], "to": value, "effect": effect, "count": count})
    return out


def _count(db: Session, *where) -> int:
    return db.scalar(select(func.count()).select_from(LogEntry).where(*where)) or 0


def apply(
    db: Session, changes: dict[str, Any], actor: str, ip: str | None, now: datetime | None = None
) -> list[dict]:
    """Einstellungen speichern und auf vorhandene Daten anwenden. Committet."""
    from tesseract import locations, logs
    from tesseract.rollup import run as rollup

    now = now or utcnow()
    plan = preview(db, changes, now)
    if not plan:
        return []
    _overwrite(db)
    set_general(db, {KEYS[p["key"]]: p["to"] for p in plan})
    g = get_general(db)
    keys = {p["key"] for p in plan}
    # Tageswerte sichern, bevor Einträge verschwinden
    while rollup(db, now):
        pass
    if "logs_days" in keys:
        logs.prune(db, g["logs_days"])
    if "locations" in keys and not g["locations_enabled"]:
        locations.wipe(db)
    if "query" in keys and g["privacy_query"] != "keep":
        _functions(db)
        clean = func.tesseract_uri(LogEntry.uri, g["privacy_query"])
        _update(db, LogEntry, [LogEntry.uri.like("%?%"), LogEntry.uri != clean], {"uri": clean})
    if "visitors" in keys and g["privacy_visitors"] == "hmac":
        _convert_visitors(db, now)
    audit.record(
        db,
        actor=actor,
        action="privacy_changed",
        target="Datenschutz",
        details={
            p["key"]: [p["from"], p["to"], *([p["count"]] if p["count"] else [])] for p in plan
        },
        ip=ip,
    )
    db.commit()
    enforce(db, g, now)
    db.expire_all()
    return plan


# ---------- Checkliste ----------


def third_parties(db: Session, settings, g: dict[str, Any]) -> list[dict[str, str]]:
    """Dienste, mit denen Tesseract gerade verbunden ist – nur Rechnername, keine Zugangsdaten."""
    from tesseract import backup, gitmirror, ldapsync, notify, sso

    def host(url: str) -> str:
        try:
            return urlsplit(url if "//" in url else f"//{url}").hostname or ""
        except ValueError:
            return ""

    out: list[dict[str, str]] = []

    def add(key: str, target: str = "") -> None:
        out.append({"key": key, "target": target})

    if g["cloudflare_token_enc"]:
        add("cloudflare", "api.cloudflare.com")
    n = notify.get_config(db)
    if n["ntfy"]["enabled"]:
        add("ntfy", host(n["ntfy"]["url"]))
    if n["email"]["enabled"]:
        add("email", n["email"]["host"])
    if n["webhook"]["enabled"]:
        add("webhook", host(n["webhook"]["url"]))
    if g["loki_url"]:
        add("logstore", host(g["loki_url"]))
    b = backup.get_config(db)
    if b["s3"].get("enabled"):
        add("s3", host(b["s3"]["endpoint"]))
    if (b.get("restic") or {}).get("enabled"):
        add("restic", _restic_host(b["restic"]["repository"]))
    m = gitmirror.get_config(db)
    if m["enabled"]:
        add("git", host(m["url"]) or m["url"].partition(":")[0].rpartition("@")[2])
    o = sso.get_config(db)["oidc"]
    if o["enabled"]:
        add("oidc", host(o["issuer"]))
    ldap = ldapsync.get_config(db)
    if ldap["enabled"]:
        add("ldap", host(ldap["url"]))
    if g["ip_feeds"]:
        add("ip_feeds")
    if settings.geoip_auto:
        add("geoip")
    return out


def _restic_host(repo: str) -> str:
    """„sftp:user@host:/pfad“, „rest:https://user:pass@host/“, „/mnt/backup“ → nur der Host"""
    m = re.search(r"//(?:[^/@]*@)?([^/:]+)", repo) or re.match(r"sftp:(?:[^@]*@)?([^:/]+)", repo)
    return m[1] if m else ""


def checklist(db: Session, settings) -> dict[str, Any]:
    from tesseract import backup

    g = get_general(db)
    confirmed = _setting(db, CONFIRMED)
    checks: list[dict[str, Any]] = []
    for key, value in current(g).items():
        if key == "external_short_ip" and not g["loki_url"]:
            continue
        ok = met(key, value) or (key == "locations" and "locations" in confirmed)
        checks.append({"key": key, "state": "ok" if ok else "open", "value": value})
    if g["loki_url"]:
        # die Frist steht in einem anderen Container, der Controller kann sie nicht lesen
        checks.append(
            {
                "key": "external_days",
                "state": "ok" if "external_days" in confirmed else "check",
                "value": g["loki_kind"],
            }
        )
    b = backup.get_config(db)
    on = bool(b.get("passphrase_enc"))
    keep = int(b.get("keep") or 14)
    checks.append(
        {
            "key": "backup",
            "state": "ok" if on and keep <= BACKUP_KEEP else "open" if on else "check",
            "value": keep if on else None,
        }
    )
    unknown = [
        n.name
        for n in db.scalars(select(Node).order_by(Node.name))
        if g["privacy_logfile_days"] and not _daily(n)
    ]
    return {
        "checks": checks,
        "manual": [k for k in CONFIRMABLE if k not in ("locations", "external_days")],
        "confirmed": confirmed,
        "values": current(g),
        "recommended": recommended(g, confirmed),
        "targets": RECOMMENDED,
        "locked": locked(settings),
        "logs_external": g["logs_external"],
        "third_parties": third_parties(db, settings, g),
        "logfile_by_size": unknown,
    }


def _daily(node: Node) -> bool:
    from tesseract.services import caddy_at_least

    return caddy_at_least(node.caddy_version, (2, 11))


def confirm(db: Session, key: str, done: bool, note: str, actor: str) -> None:
    value = _setting(db, CONFIRMED)
    if done:
        value[key] = {"at": utcnow().isoformat(), "by": actor, "note": note}
    else:
        value.pop(key, None)
    _set(db, CONFIRMED, value)


# ---------- Auskunft ----------


def _word(value: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w){re.escape(value)}(?!\w)")


def _mentions(e: AuditEntry, words: list[re.Pattern[str]]) -> bool:
    hay = "\n".join((e.actor, e.target, json.dumps(e.details or {}, ensure_ascii=False)))
    return any(w.search(hay) for w in words)


def _words(p: Person) -> list[re.Pattern[str]]:
    return [_word(v) for v in (p.name, p.email) if v]


def export(db: Session, p: Person) -> dict[str, Any]:
    """Alles, was zu dieser Person gespeichert ist – ohne Schlüssel, Codes und Kennwörter."""

    def rows(model, where, *fields: str) -> list[dict[str, Any]]:
        return [
            {f: getattr(r, f) for f in fields}
            for r in db.scalars(select(model).where(where).order_by(model.id))
        ]

    devices = {d.id: d.name for d in p.devices}
    group_ids = [g.id for g in p.groups]
    host_ids = select(HostGrant.host_id).where(
        or_(HostGrant.person_id == p.id, HostGrant.group_id.in_(group_ids))
    )
    words = _words(p)
    session = ("created_at", "expires_at", "ip", "user_agent")
    invites = select(Invite.id).where(Invite.person_id == p.id)
    return {
        "created": utcnow(),
        "person": {
            "name": p.name,
            "email": p.email,
            "note": p.note,
            "groups": [g.name for g in p.groups],
            "ui_role": p.ui_role,
            "disabled": p.disabled,
            "ldap_dn": p.ldap_dn,
            "created_at": p.created_at,
            "totp_enabled_at": p.totp_enabled_at,
        },
        "hosts": sorted(db.scalars(select(Host.domain).where(Host.id.in_(host_ids)))),
        "devices": rows(
            Device,
            Device.person_id == p.id,
            *("name", "platform", "serial", "not_before", "not_after", "revoked_at"),
            *("revoke_reason", "suspended_at", "last_seen_at", "created_at"),
        ),
        "passkeys": [
            {"name": k.name, "created_at": k.created_at, "last_used_at": k.last_used_at}
            for k in p.passkeys
        ],
        "invites": rows(
            Invite, Invite.person_id == p.id, "created_by", "created_at", "expires_at", "revoked_at"
        ),
        "enrollments": rows(
            Enrollment,
            Enrollment.invite_id.in_(invites),
            *("device_name", "platform", "user_agent", "ip", "status", "created_at", "decided_at"),
        ),
        "logins": rows(HostLoginSession, HostLoginSession.person_id == p.id, "method", *session)
        + rows(PersonLoginSession, PersonLoginSession.person_id == p.id, *session),
        "locations": rows(
            Location,
            Location.person_id == p.id,
            *("first_seen", "last_seen", "ip", "net", "country", "city", "as_org", "host"),
            *("source", "count"),
        ),
        "location_alerts": rows(
            LocationAlert,
            LocationAlert.person_id == p.id,
            *("created_at", "kind", "ip", "details", "status"),
        ),
        "requests": [
            {
                "ts": e.ts,
                "device": devices.get(e.device_id),
                "host": e.host,
                "method": e.method,
                "uri": e.uri,
                "status": e.status,
                "ip": e.ip,
                "country": e.country,
                "city": e.city,
                "user_agent": e.user_agent,
            }
            for e in db.scalars(
                select(LogEntry).where(LogEntry.device_id.in_(devices)).order_by(LogEntry.id)
            )
        ],
        "audit": [
            {
                "created_at": e.created_at,
                "actor": e.actor,
                "action": e.action,
                "target": e.target,
                "details": e.details,
                "ip": e.ip,
            }
            for e in db.scalars(select(AuditEntry).order_by(AuditEntry.id))
            if _mentions(e, words)
        ],
        "hints": hints(db, p),
    }


def _plain(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.isoformat(timespec="seconds")
    raise TypeError(type(v))


def to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=_plain)


def to_csv(data: dict[str, Any]) -> str:
    """Eine Zeile je Angabe: Bereich; Nummer; Feld; Wert."""

    def cell(v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, datetime):
            v = _plain(v)
        s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=_plain)
        # Adressen und User-Agents stammen von außen: nie als Formel öffnen
        return f"'{s}" if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s

    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["bereich", "nr", "feld", "wert"])
    for area, value in data.items():
        for i, item in enumerate(value if isinstance(value, list) else [value], 1):
            for k, v in (item if isinstance(item, dict) else {"": item}).items():
                w.writerow([area, i, k, cell(v)])
    # BOM, damit Excel Umlaute richtig liest
    return "\ufeff" + out.getvalue()


# ---------- Löschen ----------


def hints(db: Session, p: Person) -> list[str]:
    """Wo Tesseract nichts löschen kann."""
    from tesseract import backup, gitmirror

    out = []
    if get_general(db)["loki_url"]:
        out.append("external")
    if backup.get_config(db).get("passphrase_enc"):
        out.append("backup")
    if gitmirror.get_config(db)["enabled"]:
        out.append("git")
    if p.ldap_dn:
        out.append("ldap")
    return out


def erase_preview(db: Session, p: Person) -> dict[str, Any]:
    words = _words(p)
    return {
        "devices": len(p.devices),
        "requests": _count(db, LogEntry.device_id.in_([d.id for d in p.devices])),
        "audit": sum(_mentions(e, words) for e in db.scalars(select(AuditEntry))),
        "hints": hints(db, p),
    }


def erase(db: Session, p: Person, actor: str, ip: str | None) -> dict[str, Any]:
    """Person mit ihren Daten löschen, ihren Namen in Audit-Log und Host-Verlauf durch ein
    Pseudonym ersetzen. Committet. `audit.ChainBroken`, wenn das Audit-Log beschädigt ist –
    dann ist noch nichts gelöscht."""
    alias = f"Person-{secrets.token_hex(3)}"
    words = _words(p)
    # Gerätenamen („Annas iPhone“) nur dort ersetzen, wo es um die Person geht
    names = sorted({d.name for d in p.devices if d.name}, key=len, reverse=True)
    device_words = [(_word(n), f"{alias}-Gerät") for n in names]
    pairs = [(w, alias) for w in words]
    device_ids = [d.id for d in p.devices]
    admins = set(db.scalars(select(Admin.username)))

    def swap(v: Any, replace: list) -> Any:
        if isinstance(v, str):
            for w, new in replace:
                v = w.sub(new, v)
            return v
        if isinstance(v, list):
            return [swap(x, replace) for x in v]
        if isinstance(v, dict):
            return {swap(k, replace): swap(x, replace) for k, x in v.items()}
        return v

    def change(e: AuditEntry) -> dict[str, Any] | None:
        if not _mentions(e, words):
            return None
        full = [*pairs, *device_words]
        # gleichnamiges Admin-Konto: dessen Handlungen bleiben ihm zugeordnet
        own = e.actor not in admins
        new = {
            "actor": swap(e.actor, full)[:64] if own else e.actor,
            "target": swap(e.target, full)[:255],
            "details": swap(e.details or {}, full),
            "ip": None if own and any(w.search(e.actor) for w in words) else e.ip,
        }
        return new if any(new[k] != getattr(e, k) for k in new) else None

    _overwrite(db)
    result = audit.rewrite(db, change)
    for v in db.scalars(select(HostVersion)):
        snap = swap(v.snapshot, pairs)
        if snap != v.snapshot:
            v.snapshot = snap
        if v.actor not in admins:
            v.actor = swap(v.actor, pairs)[:64]
    deleted = 0
    if device_ids:
        deleted = (
            db.execute(delete(LogEntry).where(LogEntry.device_id.in_(device_ids))).rowcount or 0
        )
    left = hints(db, p)
    db.delete(p)
    audit.record(
        db,
        actor=actor,
        action="person_erased",
        target=alias,
        details={"requests": deleted, **result},
        ip=ip,
    )
    db.commit()
    return {"alias": alias, "requests": deleted, "audit": result["entries"], "hints": left}
