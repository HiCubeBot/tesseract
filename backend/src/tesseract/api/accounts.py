"""Faktoren der Personen für die Host-Anmeldung (TOTP, ab 1.34 auch Passkeys).

Admins erzeugen unter Nutzer › Person einen Einrichtungslink (`/a/<token>`, 7 Tage). Damit
richtet die Person ihre Faktoren selbst ein – der Admin sieht nie ein Geheimnis. Zurücksetzen
nur durch den Admin.

- Admin:      `POST/DELETE /api/persons/<id>/setup-link`, `DELETE /api/persons/<id>/totp`
- öffentlich: `GET /api/account/<token>`, `POST …/totp/start`, `POST …/totp/confirm`,
              `POST …/recovery`
"""

import io
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.orm import Session

from tesseract import audit, hostauth, totp
from tesseract.api.hostauth import check_origin
from tesseract.api.invites import public_base, qr_svg
from tesseract.db.models import Person, PersonSetupLink, utcnow
from tesseract.deps import DB, AppSettings, CurrentActor, client_ip

admin = APIRouter(tags=["accounts"])
public = APIRouter(prefix="/account", tags=["accounts"])

SETUP_PATH = "/a/"


class SetupLinkIn(BaseModel):
    """Leerer JSON-Body – erzwingt `application/json` (kein Auslösen per HTML-Formular)."""


class SetupLinkOut(BaseModel):
    url: str
    expires_at: datetime
    qr_svg: str


class AccountOut(BaseModel):
    person: str
    totp: bool
    totp_since: datetime | None
    recovery_left: int
    expires_at: datetime


class TotpStart(BaseModel):
    secret: str
    uri: str
    qr_svg: str


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class RecoveryOut(BaseModel):
    recovery_codes: list[str]


def _person(db: Session, person_id: int) -> Person:
    p = db.get(Person, person_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Person nicht gefunden")
    return p


def _svg(text: str) -> str:
    buf = io.BytesIO()
    qr_svg(text, buf)
    return buf.getvalue().decode()


# ---------- Admin ----------


@admin.post("/persons/{person_id}/setup-link")
def create_setup_link(
    person_id: int,
    _body: SetupLinkIn,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> SetupLinkOut:
    p = _person(db, person_id)
    if p.disabled:
        raise HTTPException(status.HTTP_409_CONFLICT, "Die Person ist gesperrt")
    token, link = hostauth.create_setup_link(db, p, actor.name)
    audit.record(db, actor=actor.name, action="person_setup_link", target=p.name, ip=actor.ip)
    db.commit()
    url = public_base(request, settings) + SETUP_PATH + token
    return SetupLinkOut(url=url, expires_at=link.expires_at, qr_svg=_svg(url))


@admin.delete("/persons/{person_id}/setup-link", status_code=status.HTTP_204_NO_CONTENT)
def revoke_setup_link(person_id: int, db: DB, actor: CurrentActor) -> None:
    p = _person(db, person_id)
    db.execute(delete(PersonSetupLink).where(PersonSetupLink.person_id == p.id))
    audit.record(
        db, actor=actor.name, action="person_setup_link_revoked", target=p.name, ip=actor.ip
    )
    db.commit()


@admin.delete("/persons/{person_id}/totp", status_code=status.HTTP_204_NO_CONTENT)
def reset_totp(person_id: int, db: DB, actor: CurrentActor) -> None:
    """TOTP entfernen (Handy verloren) – beendet die Anmeldungen der Person mit TOTP."""
    p = _person(db, person_id)
    p.totp_secret_enc = p.totp_pending_enc = None
    p.totp_enabled_at = p.totp_last_step = None
    p.totp_recovery = []
    hostauth.end_person_sessions(db, p.id, "totp")
    audit.record(db, actor=actor.name, action="person_totp_reset", target=p.name, ip=actor.ip)
    db.commit()


# ---------- Einrichtungsseite /a/<token> (öffentlich) ----------


def _link(db: Session, token: str) -> tuple[PersonSetupLink, Person]:
    link = hostauth.setup_link_for(db, token)
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link ungültig oder abgelaufen")
    return link, db.get(Person, link.person_id)  # type: ignore[return-value]


def _throttled(request: Request, link: PersonSetupLink) -> str:
    key = f"setup:{link.id}"
    if request.app.state.hostauth_person_throttle.blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Zu viele Versuche – bitte warten")
    return key


@public.get("/{token}")
def account(token: str, db: DB) -> AccountOut:
    link, p = _link(db, token)
    return AccountOut(
        person=p.name,
        totp=p.totp_secret_enc is not None,
        totp_since=p.totp_enabled_at,
        recovery_left=len(p.totp_recovery or []),
        expires_at=link.expires_at,
    )


@public.post("/{token}/totp/start")
def totp_start(
    token: str, _body: SetupLinkIn, request: Request, db: DB, settings: AppSettings
) -> TotpStart:
    """Neues Geheimnis (noch nicht aktiv) – erst nach Bestätigung mit einem Code."""
    check_origin(request, settings)
    _, p = _link(db, token)
    secret = totp.new_secret()
    p.totp_pending_enc = request.app.state.secretbox.encrypt(secret.encode(), totp.SECRET_CONTEXT)
    db.commit()
    uri = totp.uri(secret, p.name)
    return TotpStart(secret=secret, uri=uri, qr_svg=_svg(uri))


@public.post("/{token}/totp/confirm")
def totp_confirm(
    token: str, body: CodeIn, request: Request, db: DB, settings: AppSettings
) -> RecoveryOut:
    check_origin(request, settings)
    link, p = _link(db, token)
    key = _throttled(request, link)
    if not p.totp_pending_enc:
        raise HTTPException(status.HTTP_409_CONFLICT, "Erst einen QR-Code erzeugen")
    secret = request.app.state.secretbox.decrypt(p.totp_pending_enc, totp.SECRET_CONTEXT)
    step = totp.verify(secret.decode(), body.code, None)
    if step is None:
        request.app.state.hostauth_person_throttle.fail(key)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code stimmt nicht – Uhrzeit am Handy?")
    replaced = p.totp_secret_enc is not None
    p.totp_secret_enc, p.totp_pending_enc = p.totp_pending_enc, None
    p.totp_enabled_at, p.totp_last_step = utcnow(), step
    codes = totp.new_recovery_codes()
    p.totp_recovery = [totp.recovery_hash(c) for c in codes]
    if replaced:
        # neues Gerät: Anmeldungen mit dem alten Geheimnis enden
        hostauth.end_person_sessions(db, p.id, "totp")
    audit.record(
        db,
        actor=p.name,
        action="person_totp_enabled",
        target=p.name,
        details={"replaced": replaced},
        ip=client_ip(request),
    )
    db.commit()
    return RecoveryOut(recovery_codes=codes)


@public.post("/{token}/recovery")
def new_recovery(
    token: str, body: CodeIn, request: Request, db: DB, settings: AppSettings
) -> RecoveryOut:
    """Neue Wiederherstellungscodes (die alten gelten nicht mehr) – mit aktuellem TOTP-Code."""
    check_origin(request, settings)
    link, p = _link(db, token)
    key = _throttled(request, link)
    if not p.totp_secret_enc:
        raise HTTPException(status.HTTP_409_CONFLICT, "TOTP ist noch nicht eingerichtet")
    secret = request.app.state.secretbox.decrypt(p.totp_secret_enc, totp.SECRET_CONTEXT)
    step = totp.verify(secret.decode(), body.code, p.totp_last_step)
    if step is None:
        request.app.state.hostauth_person_throttle.fail(key)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Code stimmt nicht")
    p.totp_last_step = step
    codes = totp.new_recovery_codes()
    p.totp_recovery = [totp.recovery_hash(c) for c in codes]
    audit.record(
        db, actor=p.name, action="person_recovery_renewed", target=p.name, ip=client_ip(request)
    )
    db.commit()
    return RecoveryOut(recovery_codes=codes)
