"""Verbindungsstand der eingebundenen Dienste (#73), siehe tesseract.integrations."""

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, ValidationError

from tesseract import integrations as svc
from tesseract.api.settings import GeneralIn
from tesseract.deps import DB, AppSettings, CurrentActor
from tesseract.services import get_general

router = APIRouter(prefix="/integrations", tags=["settings"])


class TestIn(BaseModel):
    # noch nicht gespeicherte Adresse; None = die gespeicherte
    url: str | None = Field(None, max_length=500)
    logs_kind: Literal["loki", "victorialogs"] | None = None
    tenant: str | None = Field(None, max_length=100)


@router.get("")
def overview(request: Request, db: DB, _: CurrentActor) -> dict[str, Any]:
    return svc.overview(request.app, db)


@router.post("/{kind}/test")
async def test(
    kind: Literal["preview", "anubis", "authelia", "logstore", "cloudflare"],
    body: TestIn,
    request: Request,
    db: DB,
    _: CurrentActor,
    settings: AppSettings,
) -> dict[str, Any]:
    """Jetzt prüfen. Gemerkt wird das Ergebnis nur für die gespeicherte Adresse."""
    g = get_general(db)
    saved = target = svc.configured(g, kind)
    if kind in svc.URL_KEYS and body.url is not None:
        key = svc.URL_KEYS[kind]
        try:
            target = getattr(GeneralIn(**{key: body.url}), key) or ""
        except ValidationError as e:
            message = str(e.errors()[0]["msg"]).removeprefix("Value error, ")
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message) from e
    if kind == "logstore":
        url = (g["loki_url"] if body.url is None else body.url).strip().rstrip("/")
        logs_kind = body.logs_kind or g["loki_kind"]
        tenant = g["loki_tenant"] if body.tenant is None else body.tenant
        if url and not url.startswith(("http://", "https://")):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "URL des Log-Speichers muss mit http(s):// beginnen",
            )
        target = f"{logs_kind} {url}" if url else ""
    if not target:
        return {"configured": False, "saved": not saved, "results": []}
    if kind == "logstore":
        found = [await asyncio.to_thread(svc.check_logstore, request.app, url, tenant, logs_kind)]
    elif kind == "cloudflare":
        found = [await asyncio.to_thread(svc.check_cloudflare, request.app, db, settings)]
    else:
        found = await svc.check_nodes(request.app, db, kind, target)
    results = [r.out() for r in found]
    if target == saved:
        svc.store(db, kind, target, results)
        db.commit()
    return {"configured": True, "saved": target == saved, "results": results}
