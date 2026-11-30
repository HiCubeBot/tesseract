"""Host-Anmeldung durch Tesseract – öffentliche Schnittstelle (siehe hostauth.py).

- `GET  /api/hostauth/<id>/verify`   fragt Caddy per forward_auth (über die Host-Domain)
- `GET  /api/hostauth/<id>/info`     Daten für die Anmeldeseite `/h/<id>`
- `POST /api/hostauth/<id>/login`    Anmeldung (Controller-Domain, Origin-Prüfung)
- `GET  /api/hostauth/<id>/callback` Einmal-Code einlösen, Cookie setzen (über die Host-Domain)
- `GET  /api/hostauth/<id>/logout`   Abmelden (über die Host-Domain)
"""

import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from tesseract import audit, hostauth
from tesseract.auth import verify_password
from tesseract.config import Settings
from tesseract.db.models import Host
from tesseract.deps import DB, AppSettings, client_ip

public = APIRouter(prefix="/hostauth", tags=["hostauth"])

NO_STORE = {"Cache-Control": "no-store"}


class LoginInfo(BaseModel):
    domain: str
    # angebotene Anmeldewege: "password"
    methods: list[str]


class LoginIn(BaseModel):
    password: str = Field("", max_length=256)
    state: str = Field(min_length=16, max_length=64)
    # Name, unter dem der Host aufgerufen wurde (bei Wildcards nötig)
    name: str = Field("", max_length=253)
    rd: str = Field("/", max_length=2000)


class LoginOut(BaseModel):
    redirect: str


def _host(db: Session, host_id: int) -> Host:
    host = db.get(Host, host_id)
    if host is None or not hostauth.login_active(host):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekannter Dienst")
    return host


def check_origin(request: Request, settings: Settings) -> None:
    """Gegen CSRF: Anfragen mit Wirkung nur von der eigenen Anmeldeseite (Origin/Referer)."""
    domain = settings.controller_domain
    if not domain:
        return
    allowed = {f"https://{domain}"}
    if not settings.cookie_secure:
        allowed.add(f"http://{domain}")
    origin = request.headers.get("origin")
    if origin is None:
        referer = request.headers.get("referer", "")
        origin = "/".join(referer.split("/", 3)[:3]) if referer else None
    if origin not in allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Anfrage von fremder Seite abgelehnt")


def _methods(host: Host) -> list[str]:
    return ["password"] if host.login_password_hash else []


def _feed_autoban(request: Request, db: Session, settings: Settings, ip: str, domain: str) -> None:
    """Fehlversuche zählen für die Auto-Sperre (gleiche Schwelle wie WAF-Treffer)."""
    import ipaddress

    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return
    banner = getattr(request.app.state, "autoban", None)
    if banner is None:
        return
    if banner.feed(db, [(ip, domain)], what="Fehlanmeldungen/WAF-Treffer"):
        from tesseract.services import apply_all

        db.flush()
        apply_all(db, settings, request.app.state.caddy_transport)


@public.get("/{host_id}/verify")
def verify(host_id: int, request: Request, db: DB, settings: AppSettings) -> Response:
    """Von Caddy (forward_auth): 204 = angemeldet, sonst Weiterleitung zur Anmeldeseite."""
    host = db.get(Host, host_id)
    if host is None or not hostauth.login_active(host):
        # veraltete Config auf dem Node – lieber zu als offen
        return Response("Anmeldung nicht verfügbar", status.HTTP_403_FORBIDDEN, headers=NO_STORE)
    if hostauth.session_for(db, host.id, request.cookies.get(hostauth.COOKIE)) is not None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    if not settings.controller_domain:
        return Response(
            "Host-Anmeldung braucht TESSERACT_DOMAIN", status.HTTP_503_SERVICE_UNAVAILABLE
        )
    method = request.headers.get(hostauth.HEADER_METHOD, "GET").upper()
    accept = request.headers.get("accept", "")
    if method not in ("GET", "HEAD") or "text/html" not in accept:
        # Skripte, Bilder, APIs: keine Weiterleitung auf eine HTML-Seite
        return Response(
            "Anmeldung erforderlich",
            status.HTTP_401_UNAUTHORIZED,
            headers={**NO_STORE, "Content-Type": "text/plain; charset=utf-8"},
        )
    name = hostauth.target_name(host, request.headers.get(hostauth.HEADER_HOST))
    if name is None:
        return Response("Unbekannter Name", status.HTTP_400_BAD_REQUEST, headers=NO_STORE)
    state = secrets.token_urlsafe(24)
    query = {"s": state, "rd": hostauth.safe_rd(request.headers.get(hostauth.HEADER_URI))}
    if host.domain.startswith("*."):
        query["n"] = name
    url = f"https://{settings.controller_domain}/h/{host.id}?{urlencode(query)}"
    resp = RedirectResponse(url, status.HTTP_302_FOUND, headers=NO_STORE)
    resp.set_cookie(
        hostauth.STATE_COOKIE,
        state,
        max_age=hostauth.STATE_MINUTES * 60,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return resp


@public.get("/{host_id}/info")
def info(host_id: int, db: DB) -> LoginInfo:
    host = _host(db, host_id)
    return LoginInfo(domain=host.domain, methods=_methods(host))


@public.post("/{host_id}/login")
def login(host_id: int, body: LoginIn, request: Request, db: DB, settings: AppSettings) -> LoginOut:
    check_origin(request, settings)
    host = _host(db, host_id)
    ip = client_ip(request) or "?"
    throttle = request.app.state.hostauth_throttle
    key = hostauth.throttle_key(ip, host.id)
    if throttle.blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Zu viele Versuche – bitte warten")
    name = hostauth.target_name(host, body.name or None)
    if name is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unbekannter Name")
    if not host.login_password_hash or not verify_password(host.login_password_hash, body.password):
        throttle.fail(key)
        audit.record(
            db,
            actor="host-login",
            action="host_login_failed",
            target=host.domain,
            details={"method": "password"},
            ip=ip,
        )
        _feed_autoban(request, db, settings, ip, host.domain)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Passwort falsch")
    throttle.reset(key)
    hostauth.prune(db)
    code = hostauth.create_code(db, host, state=body.state, hostname=name, method="password")
    audit.record(
        db,
        actor="host-login",
        action="host_login",
        target=host.domain,
        details={"method": "password"},
        ip=ip,
    )
    db.commit()
    query = urlencode({"code": code, "rd": hostauth.safe_rd(body.rd)})
    return LoginOut(redirect=f"https://{name}{hostauth.CALLBACK_PREFIX}/callback?{query}")


_EXPIRED_PAGE = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Anmeldung</title>
<style>body{font:16px/1.6 system-ui,sans-serif;max-width:480px;margin:15vh auto;padding:0 24px}
</style></head><body><h1>Anmeldung abgelaufen</h1>
<p>Der Anmeldelink ist abgelaufen oder wurde schon benutzt.
Login expired or already used.</p><p><a href="/">Neu anmelden · Sign in again</a></p>
</body></html>"""


@public.get("/{host_id}/callback")
def callback(host_id: int, request: Request, db: DB, code: str = "", rd: str = "/") -> Response:
    """Über die Host-Domain: Code gegen Sitzungs-Cookie tauschen, zurück zur Seite."""
    host = db.get(Host, host_id)
    rec = (
        hostauth.redeem_code(db, host_id, code, request.cookies.get(hostauth.STATE_COOKIE))
        if host is not None and code and len(code) <= 128
        else None
    )
    if rec is None or host is None:
        db.commit()
        return HTMLResponse(_EXPIRED_PAGE, status.HTTP_400_BAD_REQUEST, headers=NO_STORE)
    token, seconds = hostauth.create_session(
        db,
        host,
        method=rec.method,
        person_id=rec.person_id,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    db.commit()
    resp = RedirectResponse(hostauth.safe_rd(rd), status.HTTP_302_FOUND, headers=NO_STORE)
    resp.set_cookie(
        hostauth.COOKIE,
        token,
        max_age=seconds,
        secure=True,
        httponly=True,
        samesite="lax",
        path="/",
    )
    resp.delete_cookie(hostauth.STATE_COOKIE, path="/", secure=True, httponly=True)
    return resp


@public.get("/{host_id}/logout")
def logout(host_id: int, request: Request, db: DB) -> Response:
    """Über die Host-Domain: Sitzung beenden, Cookie löschen, zurück zum Anfang."""
    host = db.get(Host, host_id)
    token = request.cookies.get(hostauth.COOKIE)
    if host is not None and hostauth.session_for(db, host.id, token) is not None:
        hostauth.end_session(db, token)
        audit.record(
            db,
            actor="host-login",
            action="host_logout",
            target=host.domain,
            ip=client_ip(request),
        )
        db.commit()
    resp = RedirectResponse("/", status.HTTP_302_FOUND, headers=NO_STORE)
    resp.delete_cookie(hostauth.COOKIE, path="/", secure=True, httponly=True)
    return resp
