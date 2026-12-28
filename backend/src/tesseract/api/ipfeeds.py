"""IP-Listen aus dem Netz für die Einordnung der Anfragen (siehe tesseract.ipfeeds)."""

import asyncio
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from tesseract import audit
from tesseract.deps import DB, AppSettings, CurrentActor
from tesseract.ipfeeds import BY_KEY
from tesseract.services import get_general, set_general

router = APIRouter(prefix="/ip-feeds", tags=["ip-feeds"])


class FeedOut(BaseModel):
    key: str
    kind: str
    label: str
    source: str
    enabled: bool
    count: int | None
    updated_at: datetime | None
    error: str | None


class FeedsIn(BaseModel):
    enabled: list[str] = Field(max_length=50)


def _status(request: Request, db, settings) -> list[FeedOut]:
    enabled = get_general(db)["ip_feeds"]
    return [FeedOut(**f) for f in request.app.state.ip_feeds.status(settings, enabled)]


async def _refresh(request: Request, db, settings, force: bool) -> None:
    state = request.app.state
    enabled = list(get_general(db)["ip_feeds"])
    await asyncio.to_thread(
        state.ip_feeds.refresh, settings, enabled, state.ip_feeds_transport, force
    )


@router.get("")
def list_feeds(request: Request, db: DB, _: CurrentActor, settings: AppSettings) -> list[FeedOut]:
    return _status(request, db, settings)


@router.put("")
async def set_feeds(
    body: FeedsIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> list[FeedOut]:
    """Listen ein- und ausschalten; neue werden gleich geladen."""
    unknown = [k for k in body.enabled if k not in BY_KEY]
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"IP-Liste {unknown[0]} unbekannt"
        )
    enabled = [k for k in BY_KEY if k in body.enabled]
    if enabled != get_general(db)["ip_feeds"]:
        set_general(db, {"ip_feeds": enabled})
        audit.record(
            db,
            actor=actor.name,
            action="ip_feeds_updated",
            target="IP-Listen",
            details={"enabled": [BY_KEY[k].label for k in enabled]},
            ip=actor.ip,
        )
        db.commit()
    await _refresh(request, db, settings, force=False)
    return _status(request, db, settings)


@router.post("/refresh")
async def refresh_feeds(
    request: Request, db: DB, _: CurrentActor, settings: AppSettings
) -> list[FeedOut]:
    await _refresh(request, db, settings, force=True)
    return _status(request, db, settings)
