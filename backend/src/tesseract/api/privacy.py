"""Einstellungen › Datenschutz (#72), siehe tesseract.privacy."""

import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from tesseract import audit
from tesseract import privacy as svc
from tesseract.db.models import Person
from tesseract.deps import DB, AppSettings, CurrentActor
from tesseract.services import apply_all

router = APIRouter(prefix="/privacy", tags=["settings"])


class Changes(BaseModel):
    """Nur mitgeschickte Felder ändern sich; 0 Tage = keine Frist."""

    logs_days: int | None = Field(None, ge=1, le=365)
    logfile_days: int | None = Field(None, ge=0, le=365)
    ip_days: int | None = Field(None, ge=0, le=365)
    query: Literal["keep", "mask", "remove"] | None = None
    visitors: Literal["ip", "hmac"] | None = None
    # mindestens ein Monat: das Audit-Log soll Vorfälle noch belegen können
    audit_days: int | None = Field(None, ge=0, le=3650)
    external_short_ip: bool | None = None
    locations: bool | None = None


class ApplyIn(Changes):
    # Pflicht, sobald Daten gelöscht oder gekürzt werden
    confirm: bool = False


class ConfirmIn(BaseModel):
    done: bool
    note: str = Field("", max_length=500)


def _changes(body: Changes, settings) -> dict[str, Any]:
    value = body.model_dump(exclude_none=True, exclude={"confirm"})
    if 0 < value.get("audit_days", 0) < 30:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Audit-Log mindestens 30 Tage aufbewahren"
        )
    fixed = [k for k in value if k in svc.locked(settings)]
    if fixed:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dieser Wert ist über die .env festgelegt – dort ändern"
        )
    return value


@router.get("")
def overview(db: DB, _: CurrentActor, settings: AppSettings) -> dict[str, Any]:
    return svc.checklist(db, settings)


@router.post("/preview")
def preview(body: Changes, db: DB, _: CurrentActor, settings: AppSettings) -> list[dict]:
    return svc.preview(db, _changes(body, settings))


@router.post("/apply")
def apply(
    body: ApplyIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> dict[str, Any]:
    changes = _changes(body, settings)
    plan = svc.preview(db, changes)
    if any(p["count"] for p in plan) and not body.confirm:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dabei werden Daten gelöscht oder gekürzt – bitte bestätigen"
        )
    done = svc.apply(db, changes, actor.name, actor.ip)
    if any(p["key"] == "logfile_days" for p in done):
        # Frist der Log-Dateien steht in der Config der Nodes
        apply_all(db, settings, request.app.state.caddy_transport)
        db.commit()
    return {"applied": done, **svc.checklist(db, settings)}


@router.put("/confirm/{key}")
def confirm(
    key: Literal["policy", "informed", "contracts", "records", "locations", "external_days"],
    body: ConfirmIn,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> dict[str, Any]:
    svc.confirm(db, key, body.done, body.note.strip(), actor.name)
    audit.record(
        db,
        actor=actor.name,
        action="privacy_confirmed" if body.done else "privacy_reopened",
        target=key,
        details={"note": body.note.strip()} if body.done and body.note.strip() else {},
        ip=actor.ip,
    )
    db.commit()
    return svc.checklist(db, settings)


# ---------- Personen ----------


def _person(db, person_id: int) -> Person:
    p = db.get(Person, person_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Person nicht gefunden")
    return p


@router.get("/persons/{person_id}/export.{fmt}")
def export(person_id: int, fmt: Literal["json", "csv"], db: DB, actor: CurrentActor) -> Response:
    """Auskunft: alle Daten einer Person als Datei."""
    p = _person(db, person_id)
    data = svc.export(db, p)
    audit.record(
        db,
        actor=actor.name,
        action="person_exported",
        target=p.name,
        details={"format": fmt},
        ip=actor.ip,
    )
    db.commit()
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", p.name).strip("-") or str(p.id)
    body, kind = (
        (svc.to_json(data), "application/json")
        if fmt == "json"
        else (svc.to_csv(data), "text/csv; charset=utf-8")
    )
    return Response(
        body,
        media_type=kind,
        headers={"Content-Disposition": f'attachment; filename="auskunft-{name}.{fmt}"'},
    )


@router.get("/persons/{person_id}/erase")
def erase_preview(person_id: int, db: DB, _: CurrentActor) -> dict[str, Any]:
    return svc.erase_preview(db, _person(db, person_id))


@router.post("/persons/{person_id}/erase")
def erase(
    person_id: int, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> dict[str, Any]:
    """Person löschen und ihren Namen im Audit-Log durch ein Pseudonym ersetzen."""
    p = _person(db, person_id)
    try:
        result = svc.erase(db, p, actor.name, actor.ip)
    except audit.ChainBroken as e:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Das Audit-Log ist beschädigt – erst klären, dann löschen",
        ) from e
    apply_all(db, settings, request.app.state.caddy_transport)
    db.commit()
    return result
