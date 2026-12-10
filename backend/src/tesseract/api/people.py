"""Gruppen, Personen und Geräte."""

import base64
import csv
import io
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tesseract import audit, pki
from tesseract.db.models import Device, Group, Person, PersonSetupLink, utcnow
from tesseract.deps import DB, AppSettings, Box, CurrentActor
from tesseract.identity import (
    CAError,
    active_device_count,
    issue_device,
    renew_device,
    revoke_device,
)
from tesseract.services import apply_all

router = APIRouter(tags=["people"])


# ---------- Schemas ----------


def _clean_name(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("Name darf nicht leer sein")
    return v


class GroupIn(BaseModel):
    name: str = Field(max_length=64)
    description: str = Field("", max_length=255)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _clean_name(v)


class GroupOut(BaseModel):
    id: int
    name: str
    description: str
    builtin: bool
    members: int
    # aus LDAP übernommen – Mitglieder pflegt der Abgleich
    ldap: bool = False


class PersonIn(BaseModel):
    name: str = Field(max_length=64)
    note: str = Field("", max_length=255)
    max_devices: int = Field(3, ge=1, le=20)
    disabled: bool = False
    group_ids: list[int] = Field(default_factory=list)
    # Zugriff auf Tesseract per Gerätezertifikat; None = beim Ändern unverändert
    ui_role: Literal["none", "read", "own", "admin"] | None = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _clean_name(v)


class GroupRef(BaseModel):
    id: int
    name: str


class DeviceOut(BaseModel):
    id: int
    person_id: int
    person_name: str
    name: str
    platform: str
    serial: str
    fingerprint: str
    not_before: datetime
    not_after: datetime
    unlimited: bool
    status: Literal["active", "expired", "revoked"]
    revoked_at: datetime | None
    revoke_reason: str
    last_seen_at: datetime | None
    created_at: datetime
    # .p12 und Passwort hinterlegt – später erneut abrufbar
    p12_stored: bool = False
    # vorläufig gesperrt (Standort-Warnung, #52) – Zertifikat bleibt gültig
    suspended_at: datetime | None = None
    suspend_reason: str = ""


class PersonOut(BaseModel):
    id: int
    name: str
    note: str
    max_devices: int
    disabled: bool
    created_at: datetime
    groups: list[GroupRef]
    devices: list[DeviceOut]
    active_devices: int
    email: str | None = None
    # aus LDAP übernommen – Name, E-Mail, LDAP-Gruppen und Sperre kommen von dort
    ldap: bool = False
    # Zugriff auf Tesseract per Gerätezertifikat: none | read | own | admin
    ui_role: str = "none"
    # Host-Anmeldung: Passkeys, TOTP eingerichtet, verbleibende Wiederherstellungscodes,
    # offener Link
    passkeys: list["PersonPasskeyOut"] = Field(default_factory=list)
    totp: bool = False
    totp_since: datetime | None = None
    recovery_left: int = 0
    setup_link_expires_at: datetime | None = None


class PersonPasskeyOut(BaseModel):
    id: int
    name: str
    # "single_device" = gerätegebunden (Hardware-Token), "multi_device" = synchronisiert
    device_type: str
    created_at: datetime
    last_used_at: datetime | None


PersonOut.model_rebuild()


class IssueIn(BaseModel):
    name: str = Field(max_length=64)
    platform: str = Field("", max_length=32)
    # None = so lange wie das Zwischenzertifikat („unbegrenzt“)
    days: int | None = Field(365, ge=1, le=3650)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _clean_name(v)


class IssueOut(BaseModel):
    device: DeviceOut
    filename: str
    password: str
    p12_base64: str


class RevokeIn(BaseModel):
    reason: str = Field("", max_length=255)


# ---------- Hilfen ----------


def device_out(d: Device) -> DeviceOut:
    return DeviceOut(
        id=d.id,
        person_id=d.person_id,
        person_name=d.person.name,
        name=d.name,
        platform=d.platform,
        serial=d.serial,
        fingerprint=pki.format_fingerprint(d.fingerprint),
        not_before=d.not_before,
        not_after=d.not_after,
        unlimited=d.unlimited,
        status=d.status,  # type: ignore[arg-type]
        revoked_at=d.revoked_at,
        revoke_reason=d.revoke_reason,
        last_seen_at=d.last_seen_at,
        created_at=d.created_at,
        p12_stored=bool(d.p12_enc),
        suspended_at=d.suspended_at,
        suspend_reason=d.suspend_reason or "",
    )


def person_out(db: Session, p: Person) -> PersonOut:
    return PersonOut(
        id=p.id,
        name=p.name,
        note=p.note,
        max_devices=p.max_devices,
        disabled=p.disabled,
        created_at=p.created_at,
        groups=[GroupRef(id=g.id, name=g.name) for g in p.groups],
        devices=[device_out(d) for d in p.devices],
        active_devices=active_device_count(db, p.id),
        email=p.email,
        ldap=p.ldap_dn is not None,
        ui_role=p.ui_role or "none",
        passkeys=[PersonPasskeyOut.model_validate(k, from_attributes=True) for k in p.passkeys],
        totp=p.totp_secret_enc is not None,
        totp_since=p.totp_enabled_at,
        recovery_left=len(p.totp_recovery or []),
        setup_link_expires_at=db.scalar(
            select(func.max(PersonSetupLink.expires_at)).where(
                PersonSetupLink.person_id == p.id, PersonSetupLink.expires_at > utcnow()
            )
        ),
    )


def _get(db: Session, model, obj_id: int, what: str):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} nicht gefunden")
    return obj


def _groups(db: Session, ids: list[int]) -> list[Group]:
    groups = list(db.scalars(select(Group).where(Group.id.in_(ids)))) if ids else []
    if len(groups) != len(set(ids)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unbekannte Gruppe")
    return groups


def _commit_unique(db: Session, what: str) -> None:
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"{what} gibt es schon") from e


def _reapply(request: Request, db: Session, settings) -> None:
    apply_all(db, settings, request.app.state.caddy_transport)
    db.commit()


# ---------- Gruppen ----------


@router.get("/groups")
def list_groups(db: DB, _: CurrentActor) -> list[GroupOut]:
    return [
        GroupOut(
            id=g.id,
            name=g.name,
            description=g.description,
            builtin=g.builtin,
            members=len(g.persons),
            ldap=g.ldap_dn is not None,
        )
        for g in db.scalars(select(Group).order_by(Group.builtin.desc(), Group.name))
    ]


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(body: GroupIn, db: DB, actor: CurrentActor) -> GroupOut:
    g = Group(name=body.name, description=body.description)
    db.add(g)
    audit.record(db, actor=actor.name, action="group_created", target=body.name, ip=actor.ip)
    _commit_unique(db, "Diese Gruppe")
    return GroupOut(id=g.id, name=g.name, description=g.description, builtin=False, members=0)


@router.put("/groups/{group_id}")
def update_group(group_id: int, body: GroupIn, db: DB, actor: CurrentActor) -> GroupOut:
    g: Group = _get(db, Group, group_id, "Gruppe")
    if g.builtin and body.name != g.name:
        raise HTTPException(status.HTTP_409_CONFLICT, "Eingebaute Gruppen behalten ihren Namen")
    g.name, g.description = body.name, body.description
    audit.record(db, actor=actor.name, action="group_updated", target=g.name, ip=actor.ip)
    _commit_unique(db, "Diese Gruppe")
    return GroupOut(
        id=g.id, name=g.name, description=g.description, builtin=g.builtin, members=len(g.persons)
    )


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: int, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> None:
    g: Group = _get(db, Group, group_id, "Gruppe")
    if g.builtin:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Eingebaute Gruppen lassen sich nicht löschen"
        )
    audit.record(db, actor=actor.name, action="group_deleted", target=g.name, ip=actor.ip)
    db.delete(g)
    db.commit()
    _reapply(request, db, settings)


# ---------- Personen ----------


@router.get("/persons")
def list_persons(db: DB, _: CurrentActor) -> list[PersonOut]:
    return [person_out(db, p) for p in db.scalars(select(Person).order_by(Person.name))]


@router.post("/persons", status_code=status.HTTP_201_CREATED)
def create_person(body: PersonIn, db: DB, actor: CurrentActor) -> PersonOut:
    p = Person(
        name=body.name,
        note=body.note,
        max_devices=body.max_devices,
        disabled=body.disabled,
        ui_role=body.ui_role or "none",
    )
    p.groups = _groups(db, body.group_ids)
    db.add(p)
    audit.record(
        db,
        actor=actor.name,
        action="person_created",
        target=body.name,
        details={"groups": [g.name for g in p.groups], "ui_role": p.ui_role},
        ip=actor.ip,
    )
    _commit_unique(db, "Eine Person mit diesem Namen")
    return person_out(db, p)


@router.get("/persons/{person_id}")
def get_person(person_id: int, db: DB, _: CurrentActor) -> PersonOut:
    return person_out(db, _get(db, Person, person_id, "Person"))


@router.put("/persons/{person_id}")
def update_person(
    person_id: int,
    body: PersonIn,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> PersonOut:
    p: Person = _get(db, Person, person_id, "Person")
    before = {
        "groups": sorted(g.name for g in p.groups),
        "disabled": p.disabled,
        "ui_role": p.ui_role,
    }
    p.name, p.note, p.max_devices, p.disabled = (
        body.name,
        body.note,
        body.max_devices,
        body.disabled,
    )
    p.groups = _groups(db, body.group_ids)
    if body.ui_role is not None:
        p.ui_role = body.ui_role
    after = {
        "groups": sorted(g.name for g in p.groups),
        "disabled": p.disabled,
        "ui_role": p.ui_role,
    }
    audit.record(
        db,
        actor=actor.name,
        action="person_updated",
        target=p.name,
        details={"before": before, "after": after} if before != after else {},
        ip=actor.ip,
    )
    _commit_unique(db, "Eine Person mit diesem Namen")
    if before != after:
        _reapply(request, db, settings)
    return person_out(db, p)


@router.delete("/persons/{person_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_person(
    person_id: int, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> None:
    p: Person = _get(db, Person, person_id, "Person")
    audit.record(
        db,
        actor=actor.name,
        action="person_deleted",
        target=p.name,
        details={"devices": len(p.devices)},
        ip=actor.ip,
    )
    db.delete(p)
    db.commit()
    _reapply(request, db, settings)


# ---------- Geräte ----------


@router.get("/devices")
def list_devices(db: DB, _: CurrentActor) -> list[DeviceOut]:
    return [device_out(d) for d in db.scalars(select(Device).order_by(Device.created_at.desc()))]


@router.post("/persons/{person_id}/devices", status_code=status.HTTP_201_CREATED)
def issue(
    person_id: int,
    body: IssueIn,
    request: Request,
    db: DB,
    box: Box,
    actor: CurrentActor,
    settings: AppSettings,
) -> IssueOut:
    """Stellt direkt ein Zertifikat aus (z. B. für das eigene Admin-Gerät). Die .p12 kommt
    sofort mit; ist „aufbewahren“ an, lässt sie sich später unter Geräte erneut abrufen."""
    p: Person = _get(db, Person, person_id, "Person")
    try:
        issued = issue_device(db, box, p, name=body.name, platform=body.platform, days=body.days)
    except CAError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    db.flush()
    audit.record(
        db,
        actor=actor.name,
        action="device_issued",
        target=f"{p.name} · {body.name}",
        details={"serial": issued.device.serial, "not_after": issued.device.not_after.isoformat()},
        ip=actor.ip,
    )
    db.commit()
    # Neues Gerät → Freigabelisten der Hosts ergänzen und neu übertragen
    _reapply(request, db, settings)
    return IssueOut(
        device=device_out(issued.device),
        filename=issued.filename,
        password=issued.password,
        p12_base64=base64.b64encode(issued.p12).decode(),
    )


class RenewIn(BaseModel):
    # None = so lange wie das Zwischenzertifikat
    days: int | None = Field(365, ge=1, le=3650)


@router.post("/devices/{device_id}/renew")
def renew(
    device_id: int,
    body: RenewIn,
    request: Request,
    db: DB,
    box: Box,
    actor: CurrentActor,
    settings: AppSettings,
) -> IssueOut:
    """Neues Zertifikat für ein bestehendes Gerät – ohne neue Registrierung, Freigaben
    bleiben. Die neue .p12 kommt genau einmal; das alte Zertifikat gilt sofort nicht mehr."""
    d: Device = _get(db, Device, device_id, "Gerät")
    try:
        issued = renew_device(db, box, d, body.days)
    except CAError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    audit.record(
        db,
        actor=actor.name,
        action="device_renewed",
        target=f"{d.person.name} · {d.name}",
        details={"serial": d.serial, "not_after": d.not_after.isoformat()},
        ip=actor.ip,
    )
    db.commit()
    _reapply(request, db, settings)
    return IssueOut(
        device=device_out(d),
        filename=issued.filename,
        password=issued.password,
        p12_base64=base64.b64encode(issued.p12).decode(),
    )


@router.post("/devices/{device_id}/revoke")
def revoke(
    device_id: int,
    body: RevokeIn,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> DeviceOut:
    d: Device = _get(db, Device, device_id, "Gerät")
    if d.revoked_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Das Gerät ist bereits gesperrt")
    revoke_device(d, body.reason)
    audit.record(
        db,
        actor=actor.name,
        action="device_revoked",
        target=f"{d.person.name} · {d.name}",
        details={"serial": d.serial, "reason": body.reason},
        ip=actor.ip,
    )
    db.commit()
    _reapply(request, db, settings)
    return device_out(d)


@router.post("/devices/{device_id}/unrevoke")
def unrevoke(
    device_id: int,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> DeviceOut:
    """Gesperrtes Gerät wieder freigeben – dasselbe Zertifikat gilt wieder (nur bis zu seinem
    Ablauf). Eine hinterlegte .p12 gibt es danach nicht mehr; „Verlängern“ stellt eine neue aus."""
    d: Device = _get(db, Device, device_id, "Gerät")
    if d.revoked_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Das Gerät ist nicht gesperrt")
    if d.person.disabled:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Die Person ist gesperrt – erst die Person entsperren"
        )
    if active_device_count(db, d.person_id) >= d.person.max_devices:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Es ist kein Platz für ein weiteres Gerät frei"
        )
    reason = d.revoke_reason
    d.revoked_at = None
    d.revoke_reason = ""
    audit.record(
        db,
        actor=actor.name,
        action="device_unrevoked",
        target=f"{d.person.name} · {d.name}",
        details={"serial": d.serial, "was": reason},
        ip=actor.ip,
    )
    db.commit()
    _reapply(request, db, settings)
    return device_out(d)


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: int, db: DB, actor: CurrentActor) -> None:
    """Gerät endgültig entfernen – nur, wenn es gesperrt oder abgelaufen ist.
    Aktive Geräte erst sperren, damit ihr Zertifikat sicher nirgends mehr gilt."""
    d: Device = _get(db, Device, device_id, "Gerät")
    if d.status == "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Aktive Geräte erst sperren, dann löschen")
    audit.record(
        db,
        actor=actor.name,
        action="device_deleted",
        target=f"{d.person.name} · {d.name}",
        details={"serial": d.serial, "fingerprint": d.fingerprint, "status": d.status},
        ip=actor.ip,
    )
    db.delete(d)
    db.commit()


@router.get("/devices/revoked.csv")
def revoked_csv(db: DB, _: CurrentActor) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(
        ["Person", "Gerät", "Seriennummer", "Fingerabdruck (SHA-256)", "Gesperrt am", "Grund"]
    )
    for d in db.scalars(
        select(Device).where(Device.revoked_at.is_not(None)).order_by(Device.revoked_at)
    ):
        w.writerow(
            [
                d.person.name,
                d.name,
                d.serial,
                pki.format_fingerprint(d.fingerprint),
                d.revoked_at.isoformat() if d.revoked_at else "",
                d.revoke_reason,
            ]
        )
    return Response(
        "﻿" + buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="gesperrte-geraete.csv"'},
    )


# ---------- Eigene Geräte (Personen per Zertifikat) ----------


class MyDevicesOut(BaseModel):
    person: str
    role: str
    # Gerät, mit dem diese Anfrage kam
    current_device: str
    devices: list[DeviceOut]
    hosts: list[str]


@router.get("/me/devices")
def my_devices(db: DB, actor: CurrentActor) -> MyDevicesOut:
    """Die eigenen Geräte und freigegebenen Hosts – für Personen mit Zugriff per Zertifikat."""
    from tesseract.db.models import Host
    from tesseract.uiaccess import granted_host_ids

    if actor.person_id is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Nur für Personen, die per Gerätezertifikat angemeldet sind"
        )
    p: Person = _get(db, Person, actor.person_id, "Person")
    ids = granted_host_ids(db, p.id)
    rows = db.scalars(select(Host).where(Host.id.in_(ids))) if ids else []
    hosts = sorted(h.domain for h in rows)
    return MyDevicesOut(
        person=p.name,
        role=actor.role,
        current_device=actor.device_name,
        devices=[device_out(d) for d in p.devices],
        hosts=hosts,
    )
