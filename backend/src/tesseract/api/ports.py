"""Port-Übersicht (#71), siehe tesseract.ports."""

import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from tesseract import audit, ports
from tesseract.api.hosts import normalize_upstream_host, probe_port
from tesseract.db.models import Node
from tesseract.deps import DB, CurrentActor

router = APIRouter(prefix="/ports", tags=["ports"])

# so viele Ports höchstens nacheinander am Ziel prüfen
MAX_PROBES = 5


class Target(BaseModel):
    address: str = Field(min_length=1, max_length=253)
    node_id: int | None = None

    @field_validator("address")
    @classmethod
    def _address(cls, v: str) -> str:
        return ports.normalize(normalize_upstream_host(v))


class ReservationIn(Target):
    port: int = Field(ge=1, le=65535)
    note: str = Field(min_length=1, max_length=100)


class SuggestIn(Target):
    start: int = Field(8000, ge=1, le=65535)
    end: int = Field(8999, ge=1, le=65535)

    @model_validator(mode="after")
    def _range(self):
        if self.end < self.start:
            raise ValueError("Der Bereich endet vor seinem Anfang")
        return self


def _published(request: Request) -> dict[int, list[dict[str, Any]]]:
    return getattr(request.app.state, "docker_published", None) or {}


async def registry(
    request: Request, db: Session, address: str = "", exclude_id: int | None = None
) -> ports.Registry:
    resolver = getattr(request.app.state, "port_resolver", None)
    if resolver is None:
        resolver = request.app.state.port_resolver = ports.Resolver()
    await resolver.prepare(ports.addresses(db, address))
    return ports.Registry(db, resolver, _published(request), exclude_id)


def _check_node(db: Session, body: Target) -> None:
    if ports.per_node(body.address) and (not body.node_id or db.get(Node, body.node_id) is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "„localhost“ und Container-Namen gelten je Node – bitte einen Node wählen",
        )


@router.get("")
async def overview(request: Request, db: DB, _: CurrentActor) -> dict[str, Any]:
    reg = await registry(request, db)
    return {
        "servers": reg.out(),
        # Nodes, deren veröffentlichte Docker-Ports bekannt sind
        "docker_nodes": sorted(reg.nodes[i].name for i in _published(request) if i in reg.nodes),
    }


@router.post("/suggest")
async def suggest(body: SuggestIn, request: Request, db: DB, _: CurrentActor) -> dict[str, Any]:
    """Nächster freier Port im Bereich. Vor dem Vorschlag kurz am Ziel prüfen, ob dort schon
    etwas antwortet – einzeln, kein Portscan."""
    _check_node(db, body)
    reg = await registry(request, db, body.address)
    skipped: set[int] = set()
    checked = False
    port = None
    for _i in range(MAX_PROBES + 1):
        port = reg.next_free(body.address, body.node_id, body.start, body.end, skipped)
        if port is None:
            break
        answer = (
            None
            if body.address == ports.LOCAL
            else await probe_port(request, db, body.node_id, body.address, port)
        )
        checked = answer is False
        if not answer:
            break
        skipped.add(port)
    else:
        port = None
    return {"port": port, "checked": checked, "skipped": sorted(skipped)}


@router.post("/reservations", status_code=status.HTTP_201_CREATED)
def reserve(body: ReservationIn, db: DB, actor: CurrentActor) -> dict[str, Any]:
    _check_node(db, body)
    node_id = body.node_id if ports.per_node(body.address) else None
    items = ports.reservations(db)
    if any(
        (r["address"], r["node_id"], r["port"]) == (body.address, node_id, body.port) for r in items
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Dieser Port ist schon reserviert")
    item = {
        "id": secrets.token_hex(6),
        "address": body.address,
        "node_id": node_id,
        "port": body.port,
        "note": body.note.strip(),
    }
    ports.save_reservations(db, [*items, item])
    _audit(db, actor, item, "reserviert")
    return item


@router.delete("/reservations/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def release(item_id: str, db: DB, actor: CurrentActor) -> None:
    items = ports.reservations(db)
    item = next((r for r in items if r["id"] == item_id), None)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reservierung nicht gefunden")
    ports.save_reservations(db, [r for r in items if r["id"] != item_id])
    _audit(db, actor, item, "freigegeben")


def _audit(db: Session, actor, item: dict[str, Any], what: str) -> None:
    audit.record(
        db,
        actor=actor.name,
        action="settings_changed",
        target="Reservierte Ports",
        details={what: f"{item['address']}:{item['port']}", "note": item["note"]},
        ip=actor.ip,
    )
    db.commit()
