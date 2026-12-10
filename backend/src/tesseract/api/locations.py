"""Standorte der Personen und Warnungen bei auffälligem Standortwechsel (#52).
Logik in tesseract/locations.py. Nur für Admins (keine Leserolle)."""

from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract import audit
from tesseract import locations as loc
from tesseract.db.models import Device, Location, LocationAlert, Person, utcnow
from tesseract.deps import DB, AppSettings, CurrentActor
from tesseract.services import get_general, set_general

router = APIRouter(tags=["locations"])

Action = Literal["off", "show", "notify", "suspend"]


class RulesIn(BaseModel):
    travel: Action = "show"
    concurrent: Action = "show"
    country: Action = "show"
    asn: Action = "show"
    datacenter: Action = "show"


class SettingsIn(BaseModel):
    enabled: bool
    rules: RulesIn
    speed_kmh: int = Field(900, ge=100, le=5000)
    known_days: int = Field(14, ge=1, le=365)


class KnownIn(BaseModel):
    days: int | None = Field(None, ge=1, le=365)


def _alert_out(db: Session, a: LocationAlert) -> dict[str, Any]:
    person = db.get(Person, a.person_id)
    device = db.get(Device, a.device_id) if a.device_id else None
    return {
        "id": a.id,
        "created_at": a.created_at,
        "person_id": a.person_id,
        "person": person.name if person else "?",
        "device_id": a.device_id,
        "device": device.name if device else None,
        "device_suspended": bool(device and device.suspended_at),
        "kind": a.kind,
        "action": a.action,
        "ip": a.ip,
        "details": a.details or {},
        "status": a.status,
        "resolved_at": a.resolved_at,
        "resolved_by": a.resolved_by,
    }


@router.get("/locations/settings")
def get_settings(db: DB) -> dict[str, Any]:
    return loc.config(get_general(db))


@router.put("/locations/settings")
def put_settings(body: SettingsIn, db: DB, actor: CurrentActor) -> dict[str, Any]:
    before = loc.config(get_general(db))
    set_general(
        db,
        {
            "locations_enabled": body.enabled,
            "location_rules": body.rules.model_dump(),
            "location_speed_kmh": body.speed_kmh,
            "location_known_days": body.known_days,
        },
    )
    if before["enabled"] and not body.enabled:
        # abgeschaltet: gesammelte Standorte sofort löschen (Datensparsamkeit)
        loc.wipe(db)
    audit.record(
        db,
        actor=actor.name,
        action="location_settings",
        details={"enabled": body.enabled, "rules": body.rules.model_dump()},
        ip=actor.ip,
    )
    db.commit()
    return loc.config(get_general(db))


@router.get("/locations/alerts")
def alerts(
    db: DB,
    status_: Annotated[Literal["open", "all"], Query(alias="status")] = "open",
    person_id: int | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    q = select(LocationAlert).order_by(LocationAlert.created_at.desc())
    if status_ == "open":
        q = q.where(LocationAlert.status == "open")
    if person_id is not None:
        q = q.where(LocationAlert.person_id == person_id)
    return [_alert_out(db, a) for a in db.scalars(q.limit(max(1, min(limit, 1000))))]


def _get_alert(db: Session, alert_id: int) -> LocationAlert:
    a = db.get(LocationAlert, alert_id)
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Warnung nicht gefunden")
    return a


@router.post("/locations/alerts/{alert_id}/known")
def mark_known(alert_id: int, body: KnownIn, db: DB, actor: CurrentActor) -> dict[str, Any]:
    """Ort ist in Ordnung: Land bzw. Netzbetreiber gelten für X Tage als normal."""
    a = _get_alert(db, alert_id)
    days = body.days or loc.config(get_general(db))["known_days"]
    loc.mark_known(db, a, days, actor.name)
    person = db.get(Person, a.person_id)
    audit.record(
        db,
        actor=actor.name,
        action="location_known",
        target=person.name if person else "?",
        details={"kind": a.kind, "days": days, "ip": a.ip},
        ip=actor.ip,
    )
    db.commit()
    return _alert_out(db, a)


@router.post("/locations/alerts/{alert_id}/close")
def close(alert_id: int, db: DB, actor: CurrentActor) -> dict[str, Any]:
    a = _get_alert(db, alert_id)
    a.status = "closed"
    a.resolved_at = utcnow()
    a.resolved_by = actor.name
    person = db.get(Person, a.person_id)
    audit.record(
        db,
        actor=actor.name,
        action="location_closed",
        target=person.name if person else "?",
        details={"kind": a.kind, "ip": a.ip},
        ip=actor.ip,
    )
    db.commit()
    return _alert_out(db, a)


@router.get("/persons/{person_id}/locations")
def person_locations(person_id: int, db: DB, days: int = 30) -> dict[str, Any]:
    """Orte (zusammengefasst), Verlauf und Kartenpunkte einer Person."""
    person = db.get(Person, person_id)
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Person nicht gefunden")
    cfg = loc.config(get_general(db))
    days = max(1, min(days, 365))
    since = utcnow() - timedelta(days=days)
    rows = list(
        db.scalars(
            select(Location)
            .where(Location.person_id == person_id, Location.last_seen >= since)
            .order_by(Location.last_seen.desc())
        )
    )
    names = {d.id: d.name for d in person.devices}
    places: dict[tuple, dict[str, Any]] = {}
    for r in rows:
        key = (r.net, r.country, r.city, r.asn)
        p = places.get(key)
        if p is None:
            p = places[key] = {
                "net": r.net,
                "country": r.country,
                "city": r.city,
                "lat": r.lat,
                "lon": r.lon,
                "asn": r.asn,
                "as_org": r.as_org,
                "datacenter": loc.datacenter(r.as_org),
                "count": 0,
                "first_seen": r.first_seen,
                "last_seen": r.last_seen,
                "ips": [],
                "devices": [],
                "sources": [],
            }
        p["count"] += r.count
        p["first_seen"] = min(p["first_seen"], r.first_seen)
        p["last_seen"] = max(p["last_seen"], r.last_seen)
        if r.ip not in p["ips"] and len(p["ips"]) < 20:
            p["ips"].append(r.ip)
        dev = names.get(r.device_id) if r.device_id else None
        if dev and dev not in p["devices"]:
            p["devices"].append(dev)
        if r.source not in p["sources"]:
            p["sources"].append(r.source)
    history = [
        {
            "hour": r.hour,
            "first_seen": r.first_seen,
            "last_seen": r.last_seen,
            "ip": r.ip,
            "net": r.net,
            "country": r.country,
            "city": r.city,
            "asn": r.asn,
            "as_org": r.as_org,
            "lat": r.lat,
            "lon": r.lon,
            "device": names.get(r.device_id) if r.device_id else None,
            "source": r.source,
            "host": r.host,
            "count": r.count,
        }
        for r in rows[:500]
    ]
    return {
        "enabled": cfg["enabled"],
        "days": days,
        "places": sorted(places.values(), key=lambda p: p["last_seen"], reverse=True),
        "history": history,
        "alerts": alerts(db, "all", person_id, 100),
    }


class SuspendIn(BaseModel):
    reason: str = Field("", max_length=255)


def _device(db: Session, device_id: int) -> Device:
    d = db.get(Device, device_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden")
    return d


@router.post("/devices/{device_id}/suspend")
def suspend(
    device_id: int,
    body: SuspendIn,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> dict[str, Any]:
    """Gerät vorläufig sperren: Zertifikat bleibt gültig, Caddy lässt es nicht durch."""
    from tesseract.api.people import device_out
    from tesseract.services import apply_all

    d = _device(db, device_id)
    if d.suspended_at is None:
        d.suspended_at = utcnow()
        d.suspend_reason = body.reason or "von Hand"
        audit.record(
            db,
            actor=actor.name,
            action="device_suspended",
            target=f"{d.person.name} · {d.name}",
            details={"reason": d.suspend_reason},
            ip=actor.ip,
        )
        db.commit()
        apply_all(db, settings, request.app.state.caddy_transport)
        db.commit()
    return device_out(d).model_dump()


@router.post("/devices/{device_id}/unsuspend")
def unsuspend(
    device_id: int,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> dict[str, Any]:
    """Vorläufige Sperre aufheben – offene Warnungen zu diesem Gerät gelten als erledigt."""
    from tesseract.api.people import device_out
    from tesseract.services import apply_all

    d = _device(db, device_id)
    if d.suspended_at is not None:
        was = d.suspend_reason
        d.suspended_at = None
        d.suspend_reason = ""
        now = utcnow()
        for a in db.scalars(
            select(LocationAlert).where(
                LocationAlert.device_id == d.id, LocationAlert.status == "open"
            )
        ):
            a.status = "closed"
            a.resolved_at = now
            a.resolved_by = actor.name
        audit.record(
            db,
            actor=actor.name,
            action="device_unsuspended",
            target=f"{d.person.name} · {d.name}",
            details={"was": was},
            ip=actor.ip,
        )
        db.commit()
        apply_all(db, settings, request.app.state.caddy_transport)
        db.commit()
    return device_out(d).model_dump()
