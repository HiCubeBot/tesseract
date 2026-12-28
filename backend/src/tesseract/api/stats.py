"""Statistik (Phase 5): Sicherheit, Traffic & Leistung, Nutzung."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from tesseract import stats, stats_external, statsview
from tesseract import timerange as tr
from tesseract.deps import DB, CurrentActor
from tesseract.logstore import StoreError, store_for
from tesseract.services import get_general

router = APIRouter(prefix="/stats", tags=["stats"])

Range = Literal["24h", "7d", "30d"]
RangeAll = Literal["24h", "7d", "30d", "all"]
From = Annotated[datetime | None, Query(alias="from")]


def _window(range: Range = "24h", frm: From = None, to: datetime | None = None) -> tr.Window:
    """Zeitraum der Seite: `range` oder ein eigener Ausschnitt `from`/`to` (#51)."""
    return tr.window(range, frm, to)


Win = Annotated[tr.Window, Depends(_window)]


def _store(request: Request, db):
    return store_for(get_general(db), getattr(request.app.state, "loki_transport", None))


def _run(fn, *args) -> dict[str, Any]:
    try:
        return fn(*args)
    except StoreError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e


def _external(fn, *args) -> dict[str, Any]:
    try:
        return {**fn(*args), "source": "external"}
    except StoreError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e


@router.get("/security")
def security(request: Request, db: DB, _: CurrentActor, w: Win, node: str = "") -> dict[str, Any]:
    store = _store(request, db)
    data = (
        _external(stats_external.security, store, w, node or None)
        if store
        else stats.security(db, w, node or None)
    )
    from tesseract.deps import client_ip
    from tesseract.geoip import status as geoip_status
    from tesseract.services import resolve_ranges

    g = get_general(db)
    internal = resolve_ranges(db, g["internal_networks"], g["internal_list_ids"])
    extra = _run(
        statsview.security_extra,
        _any_store(request, db),
        db,
        w,
        node or None,
        client_ip(request),
        internal,
    )
    return {
        **data,
        **extra,
        **w.info(),
        "geoip": request.app.state.logs.geo.ready,
        # Quellenangabe (DB-IP verlangt sie bei Weitergabe von Auswertungen)
        "geoip_attribution": geoip_status(request.app)["attribution"],
    }


@router.get("/traffic")
def traffic(
    request: Request,
    db: DB,
    _: CurrentActor,
    range: RangeAll = "24h",
    frm: From = None,
    to: datetime | None = None,
    node: str = "",
) -> dict[str, Any]:
    if range == "all" and frm is None and to is None:
        # gesamter Zeitraum aus den verdichteten Tageswerten (immer aus SQLite)
        return {"range": "all", **statsview.traffic_all(db, node or None)}
    w = tr.window("24h" if range == "all" else range, frm, to)
    store = _store(request, db)
    if store:
        data = _external(stats_external.traffic, store, w, node or None)
    else:
        data = stats.traffic(db, w, node or None)
    extra = _run(statsview.traffic_extra, _any_store(request, db), w, node or None)
    return {**data, **extra, **w.info()}


@router.get("/geo")
def geo(
    request: Request,
    db: DB,
    _: CurrentActor,
    w: Win,
    node: str = "",
    which: Literal["all", "denied", "allowed"] = "all",
    country: Annotated[str, Query(pattern=r"^([A-Za-z]{2})?$")] = "",
    host: Annotated[str, Query(max_length=255)] = "",
    city: Annotated[str, Query(max_length=64)] = "",
    asn: Annotated[int | None, Query(ge=0, le=4_294_967_295)] = None,
) -> dict[str, Any]:
    """Herkunft für die Karte: Länder, Städte (mit Stadt-Datenbank), Netzbetreiber (mit ASN),
    je mit Anteil der Abgelehnten; wahlweise nur für einen Host.
    Mit `country` (ISO-Code) nur Städte und Netzbetreiber dieses Landes plus Zusammenfassung,
    mit `city` bzw. `asn` zusätzlich die häufigsten Adressen dieser Stadt bzw. dieses Netzes."""
    from tesseract.geoip import status as geoip_status

    data = _run(
        statsview.geo,
        _any_store(request, db),
        w,
        node or None,
        which,
        country.upper() or None,
        host.strip().lower() or None,
        city.strip() or None,
        asn,
    )
    g = request.app.state.logs.geo
    return {
        **data,
        **w.info(),
        "geoip": g.ready,
        "cities_db": g.cities,
        "asn_db": g.asn,
        "geoip_attribution": geoip_status(request.app)["attribution"],
    }


@router.get("/records")
def records(db: DB, _: CurrentActor) -> dict[str, Any]:
    """Rekorde seit Beginn der Aufzeichnung (aus den Tages- und Stundenwerten)."""
    return statsview.records(db)


@router.get("/bots")
def bots(db: DB, _: CurrentActor, w: Win, node: str = "") -> dict[str, Any]:
    """Bot-Schutz (Anubis): Prüfungen, Abweisungen, bestanden – immer aus der eigenen Datenbank."""
    from tesseract import botstats

    return {
        **botstats.bots(db, w, node or None),
        **w.info(),
        "anubis": bool(get_general(db)["anubis_url"]),
    }


@router.get("/usage")
def usage(request: Request, db: DB, _: CurrentActor, range: Range = "7d") -> dict[str, Any]:
    store = _store(request, db)
    if store:
        return _external(stats_external.usage, db, store, range)
    return stats.usage(db, range)


@router.get("/countries")
def countries(
    request: Request,
    db: DB,
    _: CurrentActor,
    w: Win,
    node: str = "",
    which: Literal["all", "denied", "allowed"] = "all",
) -> dict[str, Any]:
    """Herkunft der Anfragen für die Karte: alle, nur abgelehnte oder nur angenommene."""
    store = _store(request, db)
    data = (
        _external(stats_external.countries, store, w, node or None, which)
        if store
        else stats.countries(db, w, node or None, which)
    )
    return {**data, "geoip": request.app.state.logs.geo.ready}


def _any_store(request: Request, db):
    """Externer Speicher, wenn eingeschaltet – sonst SQLite über dieselbe Schnittstelle."""
    from tesseract.sqlstore import SqlStore

    return _store(request, db) or SqlStore(db)


def _own_domains(db, actor) -> set[str] | None:
    """Rolle „Eigene Dienste“: Domains der freigegebenen Hosts (sonst None = alle)."""
    from tesseract.db.models import Host
    from tesseract.uiaccess import visible_host_ids

    visible = visible_host_ids(db, actor)
    if visible is None:
        return None
    return {h.domain for h in db.query(Host).filter(Host.id.in_(visible))} if visible else set()


def _only_domains(data: dict[str, Any], domains: set[str]) -> dict[str, Any]:
    """Aktivität nur für diese Domains (Schlüssel = Domain)."""
    return {
        k: ({d: v for d, v in val.items() if d in domains} if isinstance(val, dict) else val)
        for k, val in data.items()
    }


@router.get("/host")
def host(request: Request, db: DB, actor: CurrentActor, domain: str, w: Win) -> dict[str, Any]:
    """Statistik eines Hosts: Kennzahlen mit Vorzeitraum, Verlauf, Herkunft, Pfade, Abgelehnte."""
    from tesseract import hoststats

    allowed = _own_domains(db, actor)
    if allowed is not None and domain.lower() not in allowed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Host nicht gefunden")

    store = _any_store(request, db)
    try:
        data = hoststats.host(store, domain.lower(), w)
    except StoreError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    return {**data, "source": store.kind}


@router.get("/origins")
def origins(
    request: Request,
    db: DB,
    actor: CurrentActor,
    w: Win,
    domain: Annotated[str, Query(max_length=255)] = "",
    node: str = "",
) -> dict[str, Any]:
    """Wer fragt an? Arten (KI, Suche, Scanner …), Dienste, Firmen und auffällige Adressen."""
    from tesseract import origins as origins_mod

    domain = domain.lower()
    allowed = _own_domains(db, actor)
    if allowed is not None and domain not in allowed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Host nicht gefunden")
    store = _any_store(request, db)
    data = _run(origins_mod.origins, store, w, request.app.state.ip_feeds, domain, node)
    return {**data, "source": store.kind}


@router.get("/activity")
def activity(request: Request, db: DB, actor: CurrentActor) -> dict[str, Any]:
    """Anfragen der letzten 24 Stunden je Host, stündlich – für die Hostliste."""
    from tesseract import hoststats

    store = _any_store(request, db)
    allowed = _own_domains(db, actor)
    try:
        data = hoststats.activity(store)
        if allowed is not None:
            data = _only_domains(data, allowed)
        return {**data, "source": store.kind}
    except StoreError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e


# ---------- Personen (#53) ----------


def _person_stats(request: Request, db, p, w: tr.Window) -> dict[str, Any]:
    from tesseract import personstats

    store = _any_store(request, db)
    try:
        data = personstats.person(store, db, p, w)
    except StoreError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    return {**data, "source": store.kind}


@router.get("/person")
def person(request: Request, db: DB, _: CurrentActor, person_id: int, w: Win) -> dict[str, Any]:
    """Statistik einer Person (Nutzer › Person › Statistik)."""
    from tesseract.db.models import Person

    p = db.get(Person, person_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Person nicht gefunden")
    return _person_stats(request, db, p, w)


@router.get("/me")
def me(request: Request, db: DB, actor: CurrentActor, w: Win) -> dict[str, Any]:
    """Eigene Statistik unter „Mein Zugang“ (per Gerätezertifikat angemeldet)."""
    from tesseract.db.models import Person

    p = db.get(Person, actor.person_id) if actor.person_id else None
    if p is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Nur für Personen, die per Gerätezertifikat angemeldet sind"
        )
    return _person_stats(request, db, p, w)


@router.get("/people")
def people(
    request: Request,
    db: DB,
    _: CurrentActor,
    range: Range = "7d",
    group_id: int | None = None,
    inactive_days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> dict[str, Any]:
    """Übersicht unter Statistik › Nutzung: aktiv, neu, ungenutzt, Ablauf, Anmeldungen, Ranking."""
    from tesseract import personstats

    store = _any_store(request, db)
    try:
        data = personstats.people(store, db, range, group_id, inactive_days)
    except StoreError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
    return {**data, "source": store.kind}
