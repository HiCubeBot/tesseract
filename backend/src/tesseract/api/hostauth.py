"""Host-Anmeldung durch Tesseract – öffentliche Schnittstelle (siehe hostauth.py).

- `GET  /api/hostauth/<id>/verify`   fragt Caddy per forward_auth (über die Host-Domain)
- `GET  /api/hostauth/<id>/info`     Daten für die Anmeldeseite `/h/<id>`
- `POST /api/hostauth/<id>/login`    Anmeldung (Controller-Domain, Origin-Prüfung)
- `GET  /api/hostauth/<id>/callback` Einmal-Code einlösen, Cookie setzen (über die Host-Domain)
- `GET  /api/hostauth/<id>/logout`   Abmelden (über die Host-Domain)
"""

import json
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from tesseract import audit, hostauth, passkeys, totp
from tesseract.auth import verify_password
from tesseract.config import Settings
from tesseract.db.models import Host, Person, utcnow
from tesseract.deps import DB, AppSettings, client_ip

public = APIRouter(prefix="/hostauth", tags=["hostauth"])

NO_STORE = {"Cache-Control": "no-store"}


class LoginInfo(BaseModel):
    domain: str
    # gemeinsames Passwort des Hosts nötig?
    password: bool
    # Faktor der Person: "none" | "totp" | "passkey" | "any"
    factor: str
    # was die Anmeldeseite anbietet
    totp: bool = False
    passkey: bool = False
    # nur gerätegebundene Schlüssel (Hardware-Token)
    hardware_only: bool = False
    # Person, die auf diesem Gerät schon angemeldet ist und den Faktor erfüllt
    remembered: str | None = None
    # Anmeldung der Person auf diesem Gerät (auch ohne passenden Faktor/Freigabe)
    person: str | None = None


class PasskeyIn(BaseModel):
    id: str = Field(max_length=64)
    credential: dict


class LoginIn(BaseModel):
    password: str = Field("", max_length=256)
    # Anmeldung mit Passkey (Antwort von navigator.credentials.get)
    passkey: PasskeyIn | None = None
    # Person (Name oder E-Mail) und Code aus der Authenticator-App bzw. Wiederherstellungscode
    username: str = Field("", max_length=255)
    code: str = Field("", max_length=32)
    # Faktor der Person für 30 Tage auf diesem Gerät merken
    remember: bool = False
    state: str = Field(min_length=16, max_length=64)
    # Name, unter dem der Host aufgerufen wurde (bei Wildcards nötig)
    name: str = Field("", max_length=253)
    rd: str = Field("/", max_length=2000)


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


def _remembered(db: Session, request: Request, host: Host):
    """(Anmeldung der Person auf diesem Gerät, Person – nur wenn sie für den Host reicht)."""
    s = hostauth.person_session_for(db, request.cookies.get(hostauth.PERSON_COOKIE))
    if s is None:
        return None, None
    person = db.get(Person, s.person_id)
    ok = (
        person is not None
        and bool(hostauth.accepted(host) & set(s.factors))
        and hostauth.is_granted(db, host, person)
    )
    return s, person if ok else None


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
    s = hostauth.session_for(db, host.id, request.cookies.get(hostauth.COOKIE))
    if s is not None and hostauth.session_valid(db, host, s):
        headers: dict[str, str] = {}
        person = db.get(Person, s.person_id) if s.person_id else None
        if person is not None:
            # Caddy reicht sie als Remote-User/Remote-Email an den Dienst weiter
            headers[hostauth.HEADER_USER] = person.name
            if person.email:
                headers[hostauth.HEADER_EMAIL] = person.email
        return Response(status_code=status.HTTP_204_NO_CONTENT, headers=headers)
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
def info(host_id: int, request: Request, db: DB) -> LoginInfo:
    host = _host(db, host_id)
    s, person = _remembered(db, request, host)
    who = db.get(Person, s.person_id) if s is not None else None
    need = hostauth.accepted(host)
    return LoginInfo(
        domain=host.domain,
        password=bool(host.login_password_required),
        factor=host.login_factor,
        totp="totp" in need,
        passkey=bool(need & {"passkey", "passkey_hw"}),
        hardware_only=bool(host.login_passkey_hardware) and bool(need & {"passkey_hw"}),
        remembered=person.name if person is not None else None,
        person=who.name if who is not None else None,
    )


def _origin_url(request: Request) -> str:
    # Hinter Vite/Caddy zählt, was der Browser als Origin sieht
    return request.headers.get("origin") or str(request.base_url)


@public.post("/{host_id}/passkey/options")
def passkey_options(host_id: int, request: Request, db: DB, settings: AppSettings) -> dict:
    """Challenge für die Anmeldung mit Passkey (auffindbar – kein Name nötig)."""
    check_origin(request, settings)
    host = _host(db, host_id)
    if not hostauth.accepted(host) & {"passkey", "passkey_hw"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dieser Dienst nimmt keine Passkeys")
    rp_id, _ = passkeys.relying_party(settings, _origin_url(request))
    return passkeys.login_options(request.app.state.person_passkey_challenges, rp_id)


def _fail(
    request: Request,
    db: Session,
    settings: Settings,
    host: Host,
    ip: str,
    key: str,
    method: str,
    person: Person | None = None,
) -> HTTPException:
    request.app.state.hostauth_throttle.fail(key)
    if person is not None:
        request.app.state.hostauth_person_throttle.fail(str(person.id))
    audit.record(
        db,
        actor=person.name if person is not None else "host-login",
        action="host_login_failed",
        target=host.domain,
        details={"method": method},
        ip=ip,
    )
    _feed_autoban(request, db, settings, ip, host.domain)
    db.commit()
    # nicht verraten, welcher Teil falsch war
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Anmeldung fehlgeschlagen")


def _check_totp(request: Request, person: Person, code: str) -> str | None:
    """Code aus der App oder Wiederherstellungscode – gibt "totp"/"recovery" oder None."""
    if not person.totp_secret_enc or not code:
        return None
    secret = request.app.state.secretbox.decrypt(person.totp_secret_enc, totp.SECRET_CONTEXT)
    step = totp.verify(secret.decode(), code, person.totp_last_step)
    if step is not None:
        person.totp_last_step = step
        return "totp"
    rest = totp.use_recovery(list(person.totp_recovery or []), code)
    if rest is not None:
        person.totp_recovery = rest
        return "recovery"
    return None


def _check_passkey(
    request: Request, db: Session, settings: Settings, host: Host, body: LoginIn
) -> tuple[Person | None, Person | None, str]:
    """Passkey prüfen: (Person bei Erfolg, Person bei Fehler, "passkey"/"passkey_hw")."""
    assert body.passkey is not None
    rp_id, origins = passkeys.relying_party(settings, _origin_url(request))
    try:
        pk, hardware = passkeys.person_login(
            db,
            request.app.state.person_passkey_challenges,
            body.passkey.id,
            body.passkey.credential,
            rp_id,
            origins,
        )
    except passkeys.PasskeyError:
        return None, None, "passkey"
    kind = "passkey_hw" if hardware else "passkey"
    person = db.get(Person, pk.person_id)
    if person is None or person.disabled or not hostauth.is_granted(db, host, person):
        return None, person, kind
    if request.app.state.hostauth_person_throttle.blocked(str(person.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Zu viele Versuche – bitte warten")
    if kind not in hostauth.accepted(host):
        # z. B. synchronisierter Passkey, der Host verlangt aber einen Hardware-Token
        return None, person, kind
    return person, None, kind


def _check_factor(
    request: Request, db: Session, settings: Settings, host: Host, body: LoginIn
) -> tuple[Person | None, Person | None, str, bool]:
    """Prüft den Faktor der Person. Gibt (Person bei Erfolg, Person für Bremse/Audit bei
    Fehler, benutzter Faktor, schon auf diesem Gerät bestätigt) zurück."""
    need = hostauth.accepted(host)
    s, remembered = _remembered(db, request, host)
    if remembered is not None and s is not None and not body.code and body.passkey is None:
        return remembered, None, sorted(need & set(s.factors))[0], True
    if body.passkey is not None:
        return (*_check_passkey(request, db, settings, host, body), False)
    person = hostauth.find_person(db, host, body.username)
    if person is None or "totp" not in need:
        return None, person, "totp", False
    if request.app.state.hostauth_person_throttle.blocked(str(person.id)):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Zu viele Versuche – bitte warten")
    kind = _check_totp(request, person, body.code)
    if kind is not None:
        return person, None, kind, False
    return None, person, "totp", False


def _observe_login(request: Request, db: Session, person: Person, host: Host, ip: str) -> None:
    """Standort der Anmeldung (#52) – für Personen ohne Zertifikat die einzige Quelle.
    Fehlgeschlagene Versuche zählen bewusst nicht: Sonst könnte ein Angreifer mit falschen
    Anmeldungen den Verlauf verfälschen und Sperren auslösen."""
    from tesseract import locations
    from tesseract.logs import named_networks
    from tesseract.services import get_general

    places = locations.tracker(db, get_general(db), named_networks(db))
    if not places.cfg["enabled"] or ip == "?":
        return
    where = request.app.state.logs.geo.lookup(ip)
    places.observe(
        ts=utcnow(), ip=ip, where=where, person_id=person.id, host=host.domain, source="login"
    )
    if any(a.action == "suspend" for a in places.alerts):
        # Anmeldungen sind schon beendet (Tracker.suspend); diese Anmeldung ablehnen
        db.commit()
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Anmeldung vorläufig gesperrt – bitte an den Admin wenden"
        )


@public.post("/{host_id}/login")
def login(host_id: int, body: LoginIn, request: Request, db: DB, settings: AppSettings) -> Response:
    check_origin(request, settings)
    host = _host(db, host_id)
    ip = client_ip(request) or "?"
    key = hostauth.throttle_key(ip, host.id)
    if request.app.state.hostauth_throttle.blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Zu viele Versuche – bitte warten")
    name = hostauth.target_name(host, body.name or None)
    if name is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unbekannter Name")
    if host.login_password_required and (
        not host.login_password_hash or not verify_password(host.login_password_hash, body.password)
    ):
        raise _fail(request, db, settings, host, ip, key, "password")
    person: Person | None = None
    kind: str | None = None
    was_remembered = False
    if hostauth.accepted(host):
        person, failed, kind, was_remembered = _check_factor(request, db, settings, host, body)
        if person is None:
            raise _fail(request, db, settings, host, ip, key, kind, failed)
        request.app.state.hostauth_person_throttle.reset(str(person.id))
    request.app.state.hostauth_throttle.reset(key)
    hostauth.prune(db)
    if person is not None:
        _observe_login(request, db, person, host, ip)
    # Wiederherstellungscode zählt wie TOTP
    factor = "totp" if kind == "recovery" else kind
    method = hostauth.method_for(host, factor)
    code = hostauth.create_code(
        db,
        host,
        state=body.state,
        hostname=name,
        method=method,
        person_id=person.id if person else None,
    )
    details: dict = {"method": method}
    if was_remembered:
        details["remembered"] = True
    if kind == "recovery" and person is not None:
        details["recovery_code"] = True
        details["recovery_left"] = len(person.totp_recovery or [])
    audit.record(
        db,
        actor=person.name if person else "host-login",
        action="host_login",
        target=host.domain,
        details=details,
        ip=ip,
    )
    query = urlencode({"code": code, "rd": hostauth.safe_rd(body.rd)})
    resp = Response(
        json.dumps({"redirect": f"https://{name}{hostauth.CALLBACK_PREFIX}/callback?{query}"}),
        media_type="application/json",
        headers=NO_STORE,
    )
    if person is not None and factor and not was_remembered:
        # Faktor der Person gilt auf diesem Gerät auch für weitere Hosts (mit den Faktoren
        # einer schon bestehenden Anmeldung derselben Person)
        old = hostauth.person_session_for(db, request.cookies.get(hostauth.PERSON_COOKIE))
        factors = [factor, *(old.factors if old and old.person_id == person.id else [])]
        token, max_age = hostauth.create_person_session(
            db,
            person,
            factors,
            remember=body.remember,
            ip=ip,
            user_agent=request.headers.get("user-agent"),
        )
        resp.set_cookie(
            hostauth.PERSON_COOKIE,
            token,
            max_age=max_age,
            secure=settings.cookie_secure,
            httponly=True,
            samesite="strict",
            path="/",
        )
    db.commit()
    return resp


@public.post("/person/logout", status_code=status.HTTP_204_NO_CONTENT)
def person_logout(request: Request, db: DB, settings: AppSettings) -> Response:
    """Anmeldung der Person auf diesem Gerät beenden (Anmeldeseite: „Nicht du?“)."""
    check_origin(request, settings)
    s = hostauth.person_session_for(db, request.cookies.get(hostauth.PERSON_COOKIE))
    if s is not None:
        db.delete(s)
        db.commit()
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(hostauth.PERSON_COOKIE, path="/")
    return resp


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
