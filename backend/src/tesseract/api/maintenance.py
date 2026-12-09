"""Wartungsmodus (#48): Vorlagen für Wartungsseiten, Vorschau, Wartung je Host oder für
mehrere Hosts auf einmal. Logik in tesseract/maintenance.py."""

import re
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract import audit
from tesseract import maintenance as maint
from tesseract.db.models import Host, IpList, MaintenanceTemplate, Node, utcnow
from tesseract.deps import DB, AppSettings, CurrentActor
from tesseract.services import apply_node, get_general

router = APIRouter(tags=["maintenance"])
UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_CONTENT

# Eingaben: großzügig, die fertige Seite prüft maint.check_page (höchstens 1 MB)
MAX_FIELD = 1_400_000
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
MIME = re.compile(r"^[a-z]+/[a-z0-9.+-]+$")
PATH = re.compile(r"^/\S{0,199}$")


class FileIn(BaseModel):
    name: str
    type: str = Field(max_length=100)
    # Base64 ohne data:-Präfix
    data: str = Field(max_length=MAX_FIELD)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not FILE_NAME.fullmatch(v):
            raise ValueError("Dateiname nur aus Buchstaben, Ziffern, Punkt, - und _")
        return v

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if not MIME.fullmatch(v):
            raise ValueError("Ungültiger Dateityp")
        return v

    @field_validator("data")
    @classmethod
    def _data(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9+/=\s]*", v):
            raise ValueError("Datei muss Base64-kodiert sein")
        return re.sub(r"\s", "", v)


class PageIn(BaseModel):
    mode: Literal["simple", "html"] = "simple"
    title: str = Field(default="", max_length=200)
    text: str = Field(default="", max_length=20000)
    title_en: str = Field(default="", max_length=200)
    text_en: str = Field(default="", max_length=20000)
    # data:image/… oder leer
    logo: str = Field(default="", max_length=MAX_FIELD)
    color: str = Field(default="#4f7cff", pattern=r"^#[0-9a-fA-F]{3,8}$")
    theme: Literal["auto", "light", "dark"] = "auto"
    countdown: bool = True
    # Sekunden bis zum Neuladen (0 = aus)
    reload: int = Field(default=60, ge=0, le=3600)
    status_link: bool = True
    html: str = Field(default="", max_length=MAX_FIELD)
    files: list[FileIn] = Field(default_factory=list, max_length=20)

    @field_validator("logo")
    @classmethod
    def _logo(cls, v: str) -> str:
        if v and not re.fullmatch(r"data:image/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=]+", v):
            raise ValueError("Logo muss ein Bild (data:image/…;base64) sein")
        return v


def _checked_page(page: PageIn) -> dict[str, Any]:
    data = page.model_dump()
    names = [f["name"] for f in data["files"]]
    if len(names) != len(set(names)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Dateinamen doppelt")
    err = maint.check_page(data)
    if err:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, err)
    return data


# ---------- Vorlagen ----------


class TemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    page: PageIn


class TemplateOut(BaseModel):
    id: int
    name: str
    page: dict[str, Any]
    # Hosts, deren Wartung diese Vorlage nutzt
    used: list[str]


def _used(db: Session) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {}
    for h in db.scalars(select(Host).where(Host.maintenance.is_not(None))):
        m = h.maintenance or {}
        if m.get("template_id") and not m.get("page"):
            out.setdefault(int(m["template_id"]), []).append(h.domain)
    return out


def _tpl_out(t: MaintenanceTemplate, used: dict[int, list[str]]) -> TemplateOut:
    return TemplateOut(
        id=t.id, name=t.name, page={**maint.DEFAULT_PAGE, **t.page}, used=used.get(t.id, [])
    )


def _get_template(db: Session, tid: int) -> MaintenanceTemplate:
    t = db.get(MaintenanceTemplate, tid)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vorlage nicht gefunden")
    return t


def _name_free(db: Session, name: str, exclude: int | None = None) -> None:
    other = db.scalar(select(MaintenanceTemplate).where(MaintenanceTemplate.name == name))
    if other is not None and other.id != exclude:
        raise HTTPException(status.HTTP_409_CONFLICT, "Eine Vorlage mit diesem Namen gibt es schon")


@router.get("/maintenance/templates")
def list_templates(db: DB, _: CurrentActor) -> list[TemplateOut]:
    maint.ensure_templates(db)
    db.commit()
    used = _used(db)
    rows = db.scalars(select(MaintenanceTemplate).order_by(MaintenanceTemplate.id))
    return [_tpl_out(t, used) for t in rows]


@router.post("/maintenance/templates", status_code=status.HTTP_201_CREATED)
def create_template(body: TemplateIn, db: DB, actor: CurrentActor) -> TemplateOut:
    maint.ensure_templates(db)
    name = body.name.strip()
    _name_free(db, name)
    t = MaintenanceTemplate(name=name, page=_checked_page(body.page))
    db.add(t)
    db.flush()
    audit.record(
        db, actor=actor.name, action="maintenance_template_created", target=name, ip=actor.ip
    )
    db.commit()
    return _tpl_out(t, {})


@router.put("/maintenance/templates/{tid}")
def update_template(
    tid: int, body: TemplateIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> TemplateOut:
    t = _get_template(db, tid)
    name = body.name.strip()
    _name_free(db, name, t.id)
    t.name, t.page = name, _checked_page(body.page)
    audit.record(
        db, actor=actor.name, action="maintenance_template_updated", target=name, ip=actor.ip
    )
    db.commit()
    # laufende Wartungen mit dieser Vorlage bekommen die neue Seite
    _apply(request, db, settings, {h.node_id for h in _active_with_template(db, t.id)})
    return _tpl_out(t, _used(db))


def _active_with_template(db: Session, tid: int) -> list[Host]:
    return [
        h
        for h in db.scalars(select(Host).where(Host.maintenance_active.is_(True)))
        if (h.maintenance or {}).get("template_id") == tid and not (h.maintenance or {}).get("page")
    ]


@router.delete("/maintenance/templates/{tid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(tid: int, db: DB, actor: CurrentActor) -> None:
    t = _get_template(db, tid)
    used = _used(db).get(t.id)
    if used:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Vorlage wird gerade genutzt: {', '.join(used)}"
        )
    audit.record(
        db, actor=actor.name, action="maintenance_template_deleted", target=t.name, ip=actor.ip
    )
    db.delete(t)
    db.commit()


class PreviewIn(BaseModel):
    page: PageIn
    domain: str = Field(default="dienst.beispiel.de", max_length=253)
    end: datetime | None = None
    reason: str = Field(default="", max_length=500)
    contact: str = Field(default="", max_length=200)
    lang: Literal["de", "en"] = "de"


class PreviewOut(BaseModel):
    html: str
    # Größe der fertigen Seite in Bytes (Grenze: max_bytes)
    size: int
    max_bytes: int
    csp: str


@router.post("/maintenance/preview")
def preview(body: PreviewIn, db: DB, _: CurrentActor, settings: AppSettings) -> PreviewOut:
    page = body.page.model_dump()
    status_url = (
        f"https://{settings.controller_domain}/status"
        if get_general(db)["status_page_enabled"] and settings.controller_domain
        else ""
    )
    ctx = maint.context(body.domain, _naive(body.end), body.reason, body.contact, status_url)
    out = maint.render(page, ctx, body.lang)
    return PreviewOut(
        html=maint.with_csp_meta(out),
        size=len(out.encode()),
        max_bytes=maint.MAX_PAGE_BYTES,
        csp=maint.CSP,
    )


# ---------- Wartung je Host ----------


class MaintenanceIn(BaseModel):
    # leer = sofort; sonst geplant
    start: datetime | None = None
    # leer = bis zum Beenden von Hand
    end: datetime | None = None
    reason: str = Field(default="", max_length=500)
    contact: str = Field(default="", max_length=200)
    # nur diese Pfade (leer = ganzer Host)
    paths: list[str] = Field(default_factory=list, max_length=50)
    exempt_paths: list[str] = Field(default_factory=list, max_length=50)
    exempt_list_ids: list[int] = Field(default_factory=list, max_length=50)
    exempt_internal: bool = False
    exempt_host_devices: bool = False
    exempt_admin_devices: bool = False
    # Vorlage oder eigene Seite (page hat Vorrang)
    template_id: int | None = None
    page: PageIn | None = None

    @field_validator("paths", "exempt_paths")
    @classmethod
    def _paths(cls, v: list[str]) -> list[str]:
        out = []
        for p in v:
            p = p.strip()
            if not p:
                continue
            if not PATH.fullmatch(p):
                raise ValueError(f"Pfad muss mit / beginnen: {p}")
            out.append(p)
        return list(dict.fromkeys(out))


class BulkIn(MaintenanceIn):
    host_ids: list[int] = Field(min_length=1, max_length=500)


class BulkEndIn(BaseModel):
    host_ids: list[int] = Field(min_length=1, max_length=500)


class MaintenanceOut(BaseModel):
    host_id: int
    domain: str
    active: bool
    maintenance: dict[str, Any] | None


def _naive(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return dt.replace(microsecond=0)


def _plan(db: Session, body: MaintenanceIn) -> dict[str, Any]:
    now = utcnow()
    start, end = _naive(body.start), _naive(body.end)
    if end is not None and end <= now:
        raise HTTPException(UNPROCESSABLE, "Das Ende liegt in der Vergangenheit")
    if start is not None and end is not None and end <= start:
        raise HTTPException(UNPROCESSABLE, "Das Ende muss nach dem Beginn liegen")
    if start is not None and start <= now:
        start = None
    if body.template_id is not None and body.page is None:
        _get_template(db, body.template_id)
    lists = set(body.exempt_list_ids)
    if lists:
        found = set(db.scalars(select(IpList.id).where(IpList.id.in_(lists))))
        if found != lists:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "IP-Liste nicht gefunden")
    return {
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "reason": body.reason.strip(),
        "contact": body.contact.strip(),
        "paths": body.paths,
        "exempt_paths": body.exempt_paths,
        "exempt_list_ids": sorted(lists),
        "exempt_internal": body.exempt_internal,
        "exempt_host_devices": body.exempt_host_devices,
        "exempt_admin_devices": body.exempt_admin_devices,
        "template_id": None if body.page is not None else body.template_id,
        "page": _checked_page(body.page) if body.page is not None else None,
    }


def _get_host(db: Session, host_id: int) -> Host:
    host = db.get(Host, host_id)
    if host is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Host nicht gefunden")
    return host


def _set_plan(db: Session, host: Host, plan: dict[str, Any], actor: str, ip: str | None) -> None:
    host.maintenance = dict(plan, by=actor)
    audit.record(
        db,
        actor=actor,
        action="maintenance_planned",
        target=host.domain,
        ip=ip,
        details={
            k: v
            for k, v in {
                "start": plan["start"],
                "end": plan["end"],
                "reason": plan["reason"] or None,
                "paths": plan["paths"] or None,
            }.items()
            if v
        },
    )
    want = maint.due(host.maintenance, utcnow())
    if want != host.maintenance_active:
        maint.set_active(db, host, want, actor)


def _end(db: Session, host: Host, actor: str, ip: str | None) -> bool:
    """Wartung sofort beenden bzw. geplante absagen. False = es gab keine."""
    if host.maintenance is None and not host.maintenance_active:
        return False
    if host.maintenance_active:
        maint.set_active(db, host, False, actor)
    else:
        audit.record(db, actor=actor, action="maintenance_cancelled", target=host.domain, ip=ip)
    host.maintenance = None
    return True


def _apply(request: Request, db: Session, settings: Any, nodes: set[int]) -> list[str]:
    errors = []
    for nid in sorted(nodes):
        node = db.get(Node, nid)
        if node is None:
            continue
        err = apply_node(db, node, settings, request.app.state.caddy_transport)
        if err:
            errors.append(f"{node.name}: {err}")
    db.commit()
    return errors


def _out(host: Host) -> MaintenanceOut:
    return MaintenanceOut(
        host_id=host.id,
        domain=host.domain,
        active=host.maintenance_active,
        maintenance=host.maintenance,
    )


class Applied(BaseModel):
    hosts: list[MaintenanceOut]
    errors: list[str]


@router.get("/hosts/{host_id}/maintenance")
def get_maintenance(host_id: int, db: DB, _: CurrentActor) -> MaintenanceOut:
    return _out(_get_host(db, host_id))


@router.put("/hosts/{host_id}/maintenance")
def set_maintenance(
    host_id: int,
    body: MaintenanceIn,
    request: Request,
    db: DB,
    actor: CurrentActor,
    settings: AppSettings,
) -> Applied:
    host = _get_host(db, host_id)
    _set_plan(db, host, _plan(db, body), actor.name, actor.ip)
    db.commit()
    return Applied(hosts=[_out(host)], errors=_apply(request, db, settings, {host.node_id}))


@router.delete("/hosts/{host_id}/maintenance")
def end_maintenance(
    host_id: int, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> Applied:
    host = _get_host(db, host_id)
    if not _end(db, host, actor.name, actor.ip):
        raise HTTPException(status.HTTP_409_CONFLICT, "Keine Wartung eingerichtet")
    db.commit()
    return Applied(hosts=[_out(host)], errors=_apply(request, db, settings, {host.node_id}))


@router.post("/maintenance/hosts")
def bulk_set(
    body: BulkIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> Applied:
    """Dieselbe Wartung für mehrere Hosts auf einmal."""
    hosts = [_get_host(db, hid) for hid in dict.fromkeys(body.host_ids)]
    plan = _plan(db, body)
    for h in hosts:
        _set_plan(db, h, plan, actor.name, actor.ip)
    db.commit()
    nodes = {h.node_id for h in hosts}
    return Applied(hosts=[_out(h) for h in hosts], errors=_apply(request, db, settings, nodes))


@router.post("/maintenance/hosts/end")
def bulk_end(
    body: BulkEndIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> Applied:
    hosts = [_get_host(db, hid) for hid in dict.fromkeys(body.host_ids)]
    changed = [h for h in hosts if _end(db, h, actor.name, actor.ip)]
    db.commit()
    nodes = {h.node_id for h in changed}
    return Applied(hosts=[_out(h) for h in hosts], errors=_apply(request, db, settings, nodes))
