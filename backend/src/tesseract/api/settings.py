import re
import time
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, update

from tesseract import __version__, audit
from tesseract.api.iplists import normalize_networks
from tesseract.db.models import Device, Host, IpList, Node
from tesseract.deps import DB, AppSettings, Box, CurrentActor, admin_device_for
from tesseract.robots import DEFAULT_AI_BOTS
from tesseract.services import (
    CLOUDFLARE_CONTEXT,
    admin_devices,
    apply_all,
    apply_node,
    get_general,
    set_general,
)

router = APIRouter(prefix="/settings", tags=["settings"])


class GeneralIn(BaseModel):
    """Nur mitgeschickte Felder werden geändert (Teil-Aktualisierung)."""

    acme_email: EmailStr | None = None
    waf_default_mode: Literal["off", "detect", "block"] = "detect"
    waf_default_paranoia: int = Field(1, ge=1, le=4)
    controller_waf_mode: Literal["off", "detect", "block"] = "off"
    trusted_proxies: list[str] = Field(default_factory=list, max_length=200)
    trusted_proxy_list_ids: list[int] = Field(default_factory=list, max_length=20)
    authelia_url: str = Field("", max_length=255)
    # Bot-Schutz (Anubis): Adresse vom Node aus, erwünschte Bots, interne Netze ohne Prüfung
    anubis_url: str | None = Field(None, max_length=255)
    # Vorschaubilder der Hosts: Adresse des Dienstes (Gotenberg), leer = aus
    preview_url: str | None = Field(None, max_length=255)
    bot_allow_agents: list[str] | None = Field(None, max_length=100)
    bot_skip_internal: bool | None = None
    # None = unverändert lassen, "" = löschen
    cloudflare_token: str | None = Field(None, max_length=255)
    docker_enabled: bool | None = None
    docker_auto_activate: bool | None = None
    autoban_enabled: bool = True
    autoban_hits: int = Field(20, ge=1, le=10_000)
    autoban_window_minutes: int = Field(10, ge=1, le=1440)
    autoban_hours: int = Field(24, ge=1, le=24 * 365)
    autoban_exempt: list[str] = Field(default_factory=list, max_length=200)
    internal_networks: list[str] = Field(default_factory=list, max_length=200)
    internal_list_ids: list[int] = Field(default_factory=list, max_length=20)
    wildcard_certs: list[str] = Field(default_factory=list, max_length=20)
    device_self_renew: bool = True
    device_self_renew_days: int = Field(30, ge=1, le=365)
    # .p12 neuer Geräte aufbewahren; aus = alle hinterlegten Kopien löschen
    device_keep_p12: bool | None = None
    # Öffentliche Statusseite /status
    status_page_enabled: bool | None = None
    # robots.txt: Standard für neue Hosts, mTLS-Hosts sperren, Liste der KI-Crawler
    robots_default: Literal["off", "allow", "deny", "deny_ai"] | None = None
    robots_mtls_deny: bool | None = None
    robots_ai_bots: list[str] | None = Field(None, max_length=200)

    @field_validator("anubis_url")
    @classmethod
    def _anubis(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().rstrip("/")
        if v and not re.match(r"^https?://[A-Za-z0-9.\-\[\]:]+$", v):
            raise ValueError("Anubis-Adresse wie http://anubis:8923")
        return v

    @field_validator("preview_url")
    @classmethod
    def _preview(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().rstrip("/")
        if v and not re.match(r"^https?://[A-Za-z0-9.\-\[\]:]+$", v):
            raise ValueError("Adresse des Vorschau-Dienstes wie http://gotenberg:3000")
        return v

    @field_validator("bot_allow_agents")
    @classmethod
    def _agents(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        out = []
        for a in v:
            a = a.strip()
            if not a:
                continue
            if len(a) > 64 or not re.match(r"^[A-Za-z0-9 ._/+()-]+$", a):
                raise ValueError(f"Ungültiger User-Agent-Teil: {a}")
            out.append(a)
        return list(dict.fromkeys(out))

    @field_validator("robots_ai_bots")
    @classmethod
    def _bots(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        out = []
        for b in v:
            b = b.strip()
            if not b:
                continue
            if not re.match(r"^[A-Za-z0-9._*-]{1,64}$", b):
                raise ValueError(f"Ungültiger Crawler-Name: {b}")
            out.append(b)
        return list(dict.fromkeys(out))

    @field_validator("wildcard_certs")
    @classmethod
    def _wildcards(cls, v: list[str]) -> list[str]:
        from tesseract.api.hosts import normalize_domain

        out = []
        for w in v:
            w = w.strip().lower()
            if not w:
                continue
            if not w.startswith("*."):
                w = "*." + w
            out.append(normalize_domain(w, allow_wildcard=True))
        return list(dict.fromkeys(out))

    @field_validator("internal_networks")
    @classmethod
    def _internal(cls, v: list[str]) -> list[str]:
        return normalize_networks(v)

    @field_validator("autoban_exempt")
    @classmethod
    def _exempt(cls, v: list[str]) -> list[str]:
        return normalize_networks(v)

    authelia_headers: list[str] = Field(
        default_factory=lambda: ["Remote-User", "Remote-Groups", "Remote-Email", "Remote-Name"],
        max_length=20,
    )

    @field_validator("authelia_url")
    @classmethod
    def _authelia_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not v:
            return ""
        parts = urlsplit(v)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.path:
            raise ValueError("Adresse wie http://authelia:9091 oder https://auth.example.org")
        return v

    @field_validator("authelia_headers")
    @classmethod
    def _headers(cls, v: list[str]) -> list[str]:
        out = []
        for h in v:
            h = h.strip()
            if h and not re.fullmatch(r"[A-Za-z0-9-]{1,64}", h):
                raise ValueError(f"Ungültiger Header-Name: {h}")
            if h:
                out.append(h)
        return list(dict.fromkeys(out))

    @field_validator("trusted_proxies")
    @classmethod
    def _proxies(cls, v: list[str]) -> list[str]:
        return normalize_networks(v)


class AdminAccessIn(BaseModel):
    enabled: bool


class AdminAccessOut(BaseModel):
    enabled: bool
    admin_devices: int
    # Gerät, mit dem diese Anfrage kommt (falls Admin-Gerät)
    current_device: str | None
    can_enable: bool
    reason: str | None
    apply_error: str | None = None


class GeneralOut(BaseModel):
    acme_email: str
    waf_default_mode: str
    waf_default_paranoia: int
    controller_waf_mode: str
    trusted_proxies: list[str]
    trusted_proxy_list_ids: list[int]
    authelia_url: str
    anubis_url: str = ""
    preview_url: str = ""
    bot_allow_agents: list[str] = Field(default_factory=list)
    bot_skip_internal: bool = True
    authelia_headers: list[str]
    cloudflare_token_set: bool
    docker_enabled: bool
    docker_auto_activate: bool
    # TESSERACT_DOCKER_HOST gesetzt (lokaler Node)
    docker_local: bool
    # TESSERACT_ADMIN_NETWORKS – Netze, aus denen die Oberfläche erreichbar ist
    admin_networks: list[str]
    admin_networks_open: bool
    # Node-Schnittstelle von admin_networks ausgenommen (TESSERACT_AGENT_API_PUBLIC)
    agent_api_public: bool
    autoban_enabled: bool
    autoban_hits: int
    autoban_window_minutes: int
    autoban_hours: int
    autoban_exempt: list[str]
    internal_networks: list[str]
    internal_list_ids: list[int]
    wildcard_certs: list[str]
    device_self_renew: bool
    device_self_renew_days: int
    device_keep_p12: bool = True
    # wie viele Geräte eine hinterlegte .p12 haben
    device_p12_stored: int = 0
    device_self_renew_url: str
    status_page_enabled: bool = False
    status_page_url: str = ""
    robots_default: str = "off"
    robots_mtls_deny: bool = True
    robots_ai_bots: list[str] = Field(default_factory=list)
    # Liest der Controller das WAF-Log? (sonst sieht die Auto-Sperre keine Treffer)
    autoban_log_ready: bool
    # nur lesbar – kommen aus der Umgebung
    controller_domain: str
    # Felder, die über die Umgebung (.env) festgelegt sind und beim Start überschrieben werden
    env_managed: list[str]
    version: str


@router.get("/general")
def get_settings_general(db: DB, _: CurrentActor, settings: AppSettings) -> GeneralOut:
    g = get_general(db)
    return GeneralOut(
        acme_email=g["acme_email"],
        waf_default_mode=g["waf_default_mode"],
        waf_default_paranoia=g["waf_default_paranoia"],
        controller_waf_mode=g["controller_waf_mode"],
        trusted_proxies=g["trusted_proxies"],
        trusted_proxy_list_ids=g["trusted_proxy_list_ids"],
        authelia_url=g["authelia_url"],
        anubis_url=g["anubis_url"],
        preview_url=g["preview_url"],
        bot_allow_agents=list(g["bot_allow_agents"] or []),
        bot_skip_internal=bool(g["bot_skip_internal"]),
        authelia_headers=g["authelia_headers"],
        cloudflare_token_set=bool(g["cloudflare_token_enc"]),
        docker_enabled=g["docker_enabled"],
        docker_auto_activate=g["docker_auto_activate"],
        docker_local=bool(settings.docker_host),
        admin_networks=settings.admin_network_list,
        admin_networks_open=settings.admin_networks_open,
        agent_api_public=settings.agent_api_public,
        autoban_enabled=g["autoban_enabled"],
        autoban_hits=g["autoban_hits"],
        autoban_window_minutes=g["autoban_window_minutes"],
        autoban_hours=g["autoban_hours"],
        autoban_exempt=g["autoban_exempt"],
        internal_networks=g["internal_networks"],
        internal_list_ids=g["internal_list_ids"],
        wildcard_certs=g["wildcard_certs"],
        device_self_renew=g["device_self_renew"],
        device_self_renew_days=g["device_self_renew_days"],
        device_keep_p12=bool(g["device_keep_p12"]),
        device_p12_stored=db.scalar(
            select(func.count()).select_from(Device).where(Device.p12_enc.is_not(None))
        )
        or 0,
        device_self_renew_url=(
            f"https://{settings.controller_domain}/v" if settings.controller_domain else "/v"
        ),
        status_page_enabled=bool(g["status_page_enabled"]),
        status_page_url=(
            f"https://{settings.controller_domain}/status"
            if settings.controller_domain
            else "/status"
        ),
        robots_default=g["robots_default"],
        robots_mtls_deny=bool(g["robots_mtls_deny"]),
        robots_ai_bots=list(g["robots_ai_bots"] or DEFAULT_AI_BOTS),
        autoban_log_ready=bool(settings.caddy_waf_log and settings.waf_log_path),
        controller_domain=settings.controller_domain,
        env_managed=settings.env_managed(),
        version=__version__,
    )


@router.put("/general")
def put_settings_general(
    body: GeneralIn,
    request: Request,
    db: DB,
    box: Box,
    actor: CurrentActor,
    settings: AppSettings,
) -> GeneralOut:
    before = get_general(db)
    value = body.model_dump(exclude_unset=True, exclude={"cloudflare_token"})
    value = {
        k: v
        for k, v in value.items()
        if not (
            v is None
            and (
                k.startswith(("docker_", "robots_", "bot_"))
                or k in ("anubis_url", "preview_url")
                or k in ("status_page_enabled", "device_keep_p12")
            )
        )
    }
    if "acme_email" in value:
        value["acme_email"] = value["acme_email"] or ""
    if body.cloudflare_token is not None:
        if settings.resolved_cloudflare_token:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Der Cloudflare-Token ist über TESSERACT_CLOUDFLARE_TOKEN festgelegt – "
                "dort ändern und neu starten",
            )
        token = body.cloudflare_token.strip()
        if not token and db.scalar(select(Host.id).where(Host.tls_challenge == "dns").limit(1)):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "DNS-01 wird noch von Hosts genutzt – dort erst umstellen"
            )
        value["cloudflare_token_enc"] = (
            box.encrypt(token.encode(), CLOUDFLARE_CONTEXT) if token else ""
        )
    if (
        "authelia_url" in value
        and not value["authelia_url"]
        and db.scalar(select(Host.id).where(Host.authelia).limit(1))
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Authelia wird noch von Hosts genutzt – dort erst abschalten",
        )
    if value.get("wildcard_certs") and not (
        before["cloudflare_token_enc"] or value.get("cloudflare_token_enc")
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Wildcard-Zertifikate brauchen DNS-01 – erst den Cloudflare-Token eintragen",
        )
    nets_after = value.get("internal_networks", before["internal_networks"])
    lists_after = value.get("internal_list_ids", before["internal_list_ids"])
    if not (nets_after or lists_after) and db.scalar(select(Host.id).where(Host.internal).limit(1)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Interne Netze werden noch von Hosts genutzt – dort erst „Nur intern“ abschalten",
        )
    for i in [*value.get("trusted_proxy_list_ids", []), *value.get("internal_list_ids", [])]:
        if db.get(IpList, i) is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"IP-Liste {i} unbekannt")
    if value.get("device_keep_p12") is False and before.get("device_keep_p12", True):
        # ausgeschaltet → alle hinterlegten Kopien löschen
        db.execute(update(Device).values(p12_enc=None, p12_password_enc=None))
    set_general(db, value)
    audit.record(
        db,
        actor=actor.name,
        action="settings_changed",
        target="general",
        details=_audit_diff(before, value),
        ip=actor.ip,
    )
    db.commit()
    relevant = (
        "acme_email",
        "controller_waf_mode",
        "trusted_proxies",
        "trusted_proxy_list_ids",
        "authelia_url",
        # Bot-Schutz: Routen aller geschützten Hosts
        "anubis_url",
        "bot_allow_agents",
        "bot_skip_internal",
        "authelia_headers",
        "cloudflare_token_enc",
        "internal_networks",
        "internal_list_ids",
        "wildcard_certs",
        # Statusseite: Pfade auf der Controller-Domain öffnen bzw. schließen
        "status_page_enabled",
        # robots.txt aller Hosts hängt davon ab
        "robots_mtls_deny",
        "robots_ai_bots",
    )
    if any(before.get(k) != value.get(k, before.get(k)) for k in relevant):
        for node in db.scalars(select(Node)):
            apply_node(db, node, settings, request.app.state.caddy_transport)
        db.commit()
    return get_settings_general(db, actor, settings)


def _audit_diff(before: dict, after: dict) -> dict:
    """Nur geänderte Werte ins Audit-Log – Geheimnisse ohne Inhalt."""
    changes = {}
    for k, v in after.items():
        if before.get(k) == v:
            continue
        if k.endswith("_enc"):
            changes[k.removesuffix("_enc")] = "geändert" if v else "gelöscht"
        else:
            changes[k] = {"before": before.get(k), "after": v}
    return changes


def _admin_access(request: Request, db, settings) -> AdminAccessOut:
    g = get_general(db)
    current = admin_device_for(request, db)
    reason = None
    if not settings.controller_domain:
        reason = "Keine Controller-Domain gesetzt (TESSERACT_CONTROLLER_DOMAIN)"
    elif not admin_devices(db):
        reason = "Noch kein Gerät in der Gruppe „Admin“"
    elif current is None:
        reason = "Öffne die Oberfläche zuerst mit deinem Admin-Zertifikat"
    return AdminAccessOut(
        enabled=bool(g["admin_mtls"]),
        admin_devices=len(admin_devices(db)),
        current_device=f"{current.person.name} · {current.name}" if current else None,
        can_enable=reason is None,
        reason=reason,
    )


@router.get("/admin-access")
def get_admin_access(
    request: Request, db: DB, _: CurrentActor, settings: AppSettings
) -> AdminAccessOut:
    return _admin_access(request, db, settings)


@router.put("/admin-access")
def put_admin_access(
    body: AdminAccessIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> AdminAccessOut:
    state = _admin_access(request, db, settings)
    if body.enabled and not state.enabled and not state.can_enable:
        # Schutz vor dem Aussperren: nur mit einem gerade erkannten Admin-Gerät einschalten
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_409_CONFLICT, state.reason or "Nicht möglich")
    if body.enabled != state.enabled:
        set_general(db, {"admin_mtls": body.enabled})
        audit.record(
            db,
            actor=actor.name,
            action="admin_mtls_on" if body.enabled else "admin_mtls_off",
            target="Oberfläche",
            details={"device": state.current_device},
            ip=actor.ip,
        )
        db.commit()
        errors = apply_all(db, settings, request.app.state.caddy_transport)
        db.commit()
        out = _admin_access(request, db, settings)
        out.apply_error = "; ".join(errors) or None
        return out
    return state


class AutheliaTest(BaseModel):
    ok: bool
    detail: str


@router.post("/authelia/test")
def test_authelia(db: DB, _: CurrentActor) -> AutheliaTest:
    """Prüft vom Controller aus, ob Authelia antwortet (GET /api/health)."""
    url = get_general(db)["authelia_url"]
    if not url:
        return AutheliaTest(ok=False, detail="Keine Adresse eingetragen")
    start = time.perf_counter()
    try:
        r = httpx.get(f"{url}/api/health", timeout=5.0)
    except httpx.HTTPError as e:
        return AutheliaTest(ok=False, detail=f"nicht erreichbar: {e}")
    ms = (time.perf_counter() - start) * 1000
    if r.status_code != 200:
        return AutheliaTest(ok=False, detail=f"antwortet mit {r.status_code}")
    return AutheliaTest(ok=True, detail=f"erreichbar · {ms:.0f} ms")


# ---------- Docker-Labels ----------


@router.get("/docker")
def docker_status(request: Request, db: DB, _: CurrentActor, settings: AppSettings) -> dict:
    """Stand des Abgleichs je Node (letzter Lauf, Container, Fehler) und Hosts aus Labels."""
    g = get_general(db)
    status_by_node = getattr(request.app.state, "docker_status", None) or {}
    hosts = list(db.scalars(select(Host).where(Host.source == "docker").order_by(Host.domain)))
    return {
        "enabled": g["docker_enabled"],
        "auto_activate": g["docker_auto_activate"],
        "local": bool(settings.docker_host),
        "nodes": [{"node": name, **st} for name, st in sorted(status_by_node.items())],
        "hosts": [
            {
                "id": h.id,
                "domain": h.domain,
                "node": h.node.name,
                "container": (h.source_ref or "").split(":", 1)[-1],
                "draft": h.draft,
                "enabled": h.enabled,
            }
            for h in hosts
        ],
    }


@router.post("/docker/sync")
async def docker_sync(request: Request, db: DB, _: CurrentActor, settings: AppSettings) -> dict:
    """Lokalen Docker-Host jetzt abgleichen (Agents melden sich mit ihrem nächsten Status)."""
    import asyncio

    from tesseract import dockerlabels as dl

    if not get_general(db)["docker_enabled"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "Docker-Labels sind ausgeschaltet")
    if not settings.docker_host:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Für den lokalen Node ist TESSERACT_DOCKER_HOST nicht gesetzt",
        )
    node = db.scalar(select(Node).where(Node.kind == "local").order_by(Node.id))
    if node is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Kein lokaler Node")
    try:
        transport = getattr(request.app.state, "docker_transport", None)
        containers = await asyncio.to_thread(dl.read_containers, settings.docker_host, transport)
        published = await asyncio.to_thread(dl.read_published, settings.docker_host, transport)
        dl.set_published(request.app, node.id, published)
    except (httpx.HTTPError, ValueError) as e:
        dl.report_error(request.app, node, str(e) or e.__class__.__name__)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Docker: {e}") from e
    result = await asyncio.to_thread(dl.run_sync, request.app, db, node, containers)
    return {k: v for k, v in result.items() if k != "changed"}


# ---------- DNS-Einträge (Cloudflare) ----------


class DnsZoneIn(BaseModel):
    zone: str = Field(min_length=3, max_length=253)
    type: Literal["cname", "address"] = "cname"
    cname_target: str = Field("", max_length=253)
    ip_source: Literal["node", "custom"] = "node"
    ips: list[str] = Field(default_factory=list, max_length=20)
    proxied: bool = False


class DnsZonesIn(BaseModel):
    zones: list[DnsZoneIn] = Field(default_factory=list, max_length=50)


@router.get("/dns-zones")
def get_dns_zones(db: DB, _: CurrentActor) -> dict:
    g = get_general(db)
    return {"zones": g.get("dns_zones") or [], "token_set": bool(g["cloudflare_token_enc"])}


@router.put("/dns-zones")
def put_dns_zones(body: DnsZonesIn, request: Request, db: DB, actor: CurrentActor) -> dict:
    from tesseract.dnsrecords import normalize_zone

    zones = []
    try:
        for z in body.zones:
            zones.append(normalize_zone(z.model_dump()))
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    names = [z["zone"] for z in zones]
    if len(set(names)) != len(names):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Jede Domain nur einmal")
    before = get_general(db).get("dns_zones") or []
    set_general(db, {"dns_zones": zones})
    if before != zones:
        audit.record(
            db,
            actor=actor.name,
            action="settings_changed",
            target="DNS-Einträge",
            details={"zones": names},
            ip=actor.ip,
        )
    db.commit()
    return get_dns_zones(db, actor)


class DnsCheckIn(BaseModel):
    zone: str = Field(min_length=3, max_length=253)


@router.post("/dns-zones/check")
def check_dns_zone(
    body: DnsCheckIn, request: Request, db: DB, _: CurrentActor, settings: AppSettings
) -> dict:
    """Kann der Cloudflare-Token diese Zone lesen?"""
    from tesseract.dnsrecords import check_zone
    from tesseract.services import cloudflare_token

    err = check_zone(
        body.zone.strip().lower().rstrip("."),
        cloudflare_token(db, settings),
        getattr(request.app.state, "dns_transport", None),
    )
    return {"ok": err is None, "error": err}


class ControllerDnsIn(BaseModel):
    # None = kein Eintrag; "cname" oder "address" (A/AAAA)
    type: Literal["cname", "address"] | None = None
    # leer = Standard der Domain (bzw. IPs des lokalen Nodes)
    target: str = Field("", max_length=500)


def _controller_dns_out(db, settings) -> dict:
    from tesseract.dnsrecords import controller_config, zone_for

    g = get_general(db)
    cfg = controller_config(g)
    domain = settings.controller_domain or ""
    zone = zone_for(domain, g.get("dns_zones") or []) if domain else None
    return {
        **cfg,
        "domain": domain,
        "zone": zone["zone"] if zone else None,
        "agent_api_public": settings.agent_api_public,
    }


@router.get("/controller-dns")
def get_controller_dns(db: DB, _: CurrentActor, settings: AppSettings) -> dict:
    """DNS-Eintrag für die Tesseract-Domain selbst (damit Nodes den Controller finden)."""
    return _controller_dns_out(db, settings)


@router.put("/controller-dns")
def put_controller_dns(
    body: ControllerDnsIn, request: Request, db: DB, actor: CurrentActor, settings: AppSettings
) -> dict:
    from tesseract.dnsrecords import apply_controller, controller_config

    cfg = controller_config(get_general(db))
    before = (cfg["type"], cfg["target"])
    cfg["type"], cfg["target"] = body.type, body.target.strip()
    set_general(db, {"controller_dns": cfg})
    if before != (cfg["type"], cfg["target"]):
        audit.record(
            db,
            actor=actor.name,
            action="settings_changed",
            target="DNS-Eintrag der Tesseract-Domain",
            details={"type": body.type, "target": cfg["target"]},
            ip=actor.ip,
        )
    db.commit()
    apply_controller(db, settings, getattr(request.app.state, "dns_transport", None))
    return _controller_dns_out(db, settings)
