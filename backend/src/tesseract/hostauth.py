"""Eingebaute Host-Anmeldung: Tesseract schützt einen Host selbst (ohne Authelia).

Ablauf (siehe docs/host-anmeldung.md):
1. Caddy fragt bei jeder Anfrage per forward_auth `GET /api/hostauth/<id>/verify` an und
   schickt die Cookies der Host-Domain mit. Gültige Sitzung → 204, der Dienst antwortet.
2. Sonst leitet der Controller (über Caddy) auf die Anmeldeseite unter der Controller-Domain
   um (`/h/<id>`) und setzt auf der Host-Domain ein kurzlebiges State-Cookie.
3. Nach der Anmeldung geht es mit einem Einmal-Code zurück an den Host
   (`/.tesseract/auth/callback`). Der Controller prüft Code und State-Cookie und setzt das
   Sitzungs-Cookie – nur für diese Host-Domain, nur über HTTPS, nicht für Skripte lesbar.

Das Passwort gehört zum Host (gemeinsames Passwort), gespeichert nur als argon2-Hash.
"""

import hashlib
import ipaddress
import re
import secrets
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from tesseract.auth import LoginThrottle
from tesseract.db.models import Host, HostLoginCode, HostLoginSession, utcnow

# Sitzungs-Cookie auf der Host-Domain. „__Host-“: nur mit Secure, Path=/ und ohne Domain –
# Subdomains können es weder setzen noch lesen.
COOKIE = "__Host-tesseract-auth"
# Zufallswert vor dem Sprung zur Anmeldeseite – bindet den Einmal-Code an diesen Browser
STATE_COOKIE = "__Host-tesseract-state"
STATE_MINUTES = 15
CODE_SECONDS = 60
# Pfade auf der Host-Domain, die Caddy an den Controller weitergibt
CALLBACK_PREFIX = "/.tesseract/auth"
# Header von Caddy an den Controller (X-Forwarded-* setzt Caddy beim Proxy selbst neu)
HEADER_HOST = "X-Tesseract-Auth-Host"
HEADER_URI = "X-Tesseract-Auth-Uri"
HEADER_METHOD = "X-Tesseract-Auth-Method"

MIN_PASSWORD_LENGTH = 8
HOURS_CHOICES = (1, 12, 24, 168, 720)

_RD_RE = re.compile(r"^/(?![/\\])[^\x00-\x20\x7f]*$")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def safe_rd(rd: str | None) -> str:
    """Nur Pfade auf demselben Host – keine offene Weiterleitung (`//evil`, `/\\evil`, URLs)."""
    if not rd or len(rd) > 2000 or not _RD_RE.match(rd):
        return "/"
    return rd


def host_matches(domain: str, name: str) -> bool:
    """Passt der aufgerufene Name zum Host? Bei Wildcards genau eine Ebene darunter."""
    name = (name or "").strip().lower().rstrip(".")
    if ":" in name and not name.startswith("["):
        name = name.rsplit(":", 1)[0]  # Port weglassen
    domain = domain.lower()
    if not name:
        return False
    if domain.startswith("*."):
        first, _, rest = name.partition(".")
        return bool(first) and rest == domain[2:] and re.fullmatch(r"[a-z0-9-]+", first) is not None
    return name == domain


def target_name(host: Host, name: str | None) -> str | None:
    """Name, zu dem nach der Anmeldung zurückgeleitet wird – nie ein fremder."""
    if name and host_matches(host.domain, name):
        return name.strip().lower().rstrip(".").rsplit(":", 1)[0]
    if host.domain.startswith("*."):
        return None
    return host.domain


def throttle_key(ip: str | None, host_id: int) -> str:
    """Bremse pro IP und Host; IPv6 als /64 (sonst wechselt man einfach die Adresse)."""
    ip = ip or "?"
    try:
        addr = ipaddress.ip_address(ip)
        if addr.version == 6:
            ip = str(ipaddress.ip_network(f"{ip}/64", strict=False))
    except ValueError:
        pass
    return f"{host_id}|{ip}"


def new_throttle() -> LoginThrottle:
    # 5 Fehlversuche in 15 Minuten pro IP und Host
    return LoginThrottle(limit=5, window=900)


def login_active(host: Host) -> bool:
    """Braucht der Host (oder einer seiner Bereiche) die Anmeldung?"""
    return bool(host.login) or any(a.login for a in host.areas)


def create_code(
    db: Session, host: Host, *, state: str, hostname: str, method: str, person_id: int | None = None
) -> str:
    code = secrets.token_urlsafe(32)
    db.add(
        HostLoginCode(
            id=token_hash(code),
            host_id=host.id,
            state_hash=token_hash(state),
            hostname=hostname,
            person_id=person_id,
            method=method,
            expires_at=utcnow() + timedelta(seconds=CODE_SECONDS),
        )
    )
    return code


def redeem_code(db: Session, host_id: int, code: str, state: str | None) -> HostLoginCode | None:
    """Einmal-Code einlösen (danach gelöscht). Passt das State-Cookie nicht, gilt er nicht."""
    rec = db.get(HostLoginCode, token_hash(code))
    if rec is None:
        return None
    db.delete(rec)
    if rec.host_id != host_id or rec.expires_at <= utcnow():
        return None
    if not state or not secrets.compare_digest(rec.state_hash, token_hash(state)):
        return None
    return rec


def create_session(
    db: Session,
    host: Host,
    *,
    method: str,
    person_id: int | None,
    ip: str | None,
    user_agent: str | None,
) -> tuple[str, int]:
    """Neue Sitzung; gibt (Token, Laufzeit in Sekunden) zurück."""
    token = secrets.token_urlsafe(32)
    seconds = int(host.login_hours or 12) * 3600
    db.add(
        HostLoginSession(
            id=token_hash(token),
            host_id=host.id,
            person_id=person_id,
            method=method,
            expires_at=utcnow() + timedelta(seconds=seconds),
            ip=ip,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    return token, seconds


def session_for(db: Session, host_id: int, token: str | None) -> HostLoginSession | None:
    if not token or len(token) > 128:
        return None
    s = db.get(HostLoginSession, token_hash(token))
    if s is None or s.host_id != host_id or s.expires_at <= utcnow():
        return None
    return s


def end_session(db: Session, token: str | None) -> None:
    if token and len(token) <= 128:
        db.execute(delete(HostLoginSession).where(HostLoginSession.id == token_hash(token)))


def end_host_sessions(db: Session, host_id: int) -> None:
    """Alle Anmeldungen des Hosts beenden (z. B. nach neuem Passwort)."""
    db.execute(delete(HostLoginSession).where(HostLoginSession.host_id == host_id))


def prune(db: Session) -> None:
    now = utcnow()
    db.execute(delete(HostLoginSession).where(HostLoginSession.expires_at <= now))
    db.execute(delete(HostLoginCode).where(HostLoginCode.expires_at <= now))


def active_sessions(db: Session, host_id: int) -> int:
    return len(
        db.scalars(
            select(HostLoginSession.id).where(
                HostLoginSession.host_id == host_id, HostLoginSession.expires_at > utcnow()
            )
        ).all()
    )
