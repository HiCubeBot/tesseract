"""Standorte der Personen und Warnung bei auffälligem Standortwechsel (#52).

Beim Einlesen der Logs (Geräte mit Zertifikat) und bei der Host-Anmeldung (Personen ohne
Zertifikat) wird je Gerät bzw. Person × IP × Stunde ein Eintrag verdichtet – mit Land, Stadt,
Koordinaten und Netzbetreiber aus GeoIP. Damit funktioniert das mit jedem Log-Speicher (SQLite,
Loki, VictoriaLogs). Gelöscht wird mit der Log-Aufbewahrung.

Erkennung, sobald eine neue IP für ein Gerät bzw. eine Person auftaucht:
- **travel:** unmöglicher Ortswechsel – Entfernung / Zeit > Höchstgeschwindigkeit (900 km/h)
- **concurrent:** dasselbe Gerät innerhalb von 15 Minuten an zwei weit entfernten Orten
- **country / asn:** neues Land bzw. neuer Netzbetreiber für diese Person
- **datacenter:** Zugriff aus einem Rechenzentrum (Netzbetreiber nach Namen erkannt)

Mobilfunk- und VPN-Netzbetreiber werden mit Toleranz bewertet (doppelte Entfernung und
Geschwindigkeit), Zugriffe aus bekannten Netzen (Netze, z. B. Heimnetz, VPN) gar nicht.
Entfernungen brauchen eine Stadt-Datenbank (Koordinaten); mit reiner Länder-Datenbank prüft
Tesseract nur neue Länder und Netzbetreiber.

Reaktion je Regel: aus, nur anzeigen, benachrichtigen oder Gerät vorläufig sperren. Jeder Fund
steht im Audit-Log. „Bekannt“ markieren lässt Land bzw. Netzbetreiber für X Tage als normal gelten.
"""

import ipaddress
import logging
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from tesseract import audit
from tesseract.db.models import (
    Device,
    Location,
    LocationAlert,
    LocationKnown,
    Person,
    utcnow,
)

log = logging.getLogger("tesseract.locations")

RULES = ("travel", "concurrent", "country", "asn", "datacenter")
ACTIONS = ("off", "show", "notify", "suspend")
RULE_LABELS = {
    "travel": "Unmöglicher Ortswechsel",
    "concurrent": "Gleichzeitige Nutzung",
    "country": "Neues Land",
    "asn": "Neuer Netzbetreiber",
    "datacenter": "Zugriff aus einem Rechenzentrum",
}
DEFAULTS: dict[str, Any] = {
    # Erfassung und Erkennung an; jede Regel zunächst „nur anzeigen“
    "locations_enabled": True,
    "location_rules": dict.fromkeys(RULES, "show"),
    "location_speed_kmh": 900,
    "location_known_days": 14,
}
# unter dieser Entfernung zählt kein Ortswechsel (GeoIP ist ungenau)
MIN_KM = 300
CONCURRENT = timedelta(minutes=15)
# gleiche Warnung nicht öfter als einmal je Tag
DEDUPE = timedelta(hours=24)

# Netzbetreiber nach Namen: Mobilfunk/VPN (Toleranz) und Rechenzentren
_MOBILE = re.compile(
    r"vodafone|telefonica|o2 |t-mobile|telekom mobil|mobile|wireless|cellular|lte|"
    r"orange|swisscom|a1 telekom|drillisch|1&1 versatel mobil|"
    r"vpn|mullvad|proton|nordvpn|surfshark|expressvpn|private internet access|cloudflare warp",
    re.I,
)
_DATACENTER = re.compile(
    r"amazon|aws|google cloud|google llc|microsoft|azure|digitalocean|hetzner|ovh|linode|"
    r"akamai|contabo|scaleway|oracle|alibaba|tencent|vultr|choopa|leaseweb|ionos cloud|"
    r"strato|netcup|m247|datacamp|hostinger|hosting|data ?cent(er|re)|server|colocation",
    re.I,
)


def config(g: dict[str, Any]) -> dict[str, Any]:
    """Einstellungen aus den allgemeinen Einstellungen, ergänzt um Standardwerte."""
    rules = {**DEFAULTS["location_rules"], **(g.get("location_rules") or {})}
    return {
        "enabled": bool(g.get("locations_enabled", DEFAULTS["locations_enabled"])),
        "rules": {k: v if v in ACTIONS else "show" for k, v in rules.items() if k in RULES},
        "speed_kmh": int(g.get("location_speed_kmh") or DEFAULTS["location_speed_kmh"]),
        "known_days": int(g.get("location_known_days") or DEFAULTS["location_known_days"]),
    }


def km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    """Entfernung auf der Erdkugel (Haversine), in km."""
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def tolerant(as_org: str | None) -> bool:
    return bool(as_org and _MOBILE.search(as_org))


def datacenter(as_org: str | None) -> bool:
    return bool(as_org and _DATACENTER.search(as_org) and not tolerant(as_org))


def _private(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return a.is_private or a.is_loopback or a.is_link_local


def _net_of(ip: str, networks: list[tuple[str, list[Any]]]) -> str | None:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return None
    for name, nets in networks:
        if any(addr.version == n.version and addr in n for n in nets):
            return name
    return None


def place(loc: Location) -> dict[str, Any]:
    return {
        "ip": loc.ip,
        "net": loc.net,
        "country": loc.country,
        "city": loc.city,
        "lat": loc.lat,
        "lon": loc.lon,
        "asn": loc.asn,
        "as_org": loc.as_org,
        "at": loc.last_seen.isoformat() if loc.last_seen else None,
    }


@dataclass
class Tracker:
    """Ein Einlese-Durchgang: verdichtet und erkennt. `suspended` = Config neu übertragen."""

    db: Session
    cfg: dict[str, Any]
    networks: list[tuple[str, list[Any]]] = field(default_factory=list)
    suspended: bool = False
    alerts: list[LocationAlert] = field(default_factory=list)
    _rows: dict[tuple, Location] = field(default_factory=dict)

    def observe(
        self,
        *,
        ts: datetime,
        ip: str,
        where: dict[str, Any],
        person_id: int,
        device: Device | None = None,
        host: str = "",
        source: str = "mtls",
    ) -> Location | None:
        if not self.cfg["enabled"]:
            return None
        hour = ts.replace(minute=0, second=0, microsecond=0)
        dev_id = device.id if device is not None else None
        key = (person_id, dev_id, source, ip, hour)
        row = self._rows.get(key)
        if row is None:
            same_dev = (
                Location.device_id.is_(None) if dev_id is None else Location.device_id == dev_id
            )
            row = self.db.scalar(
                select(Location).where(
                    Location.person_id == person_id,
                    same_dev,
                    Location.source == source,
                    Location.ip == ip,
                    Location.hour == hour,
                )
            )
        if row is not None:
            self._rows[key] = row
            row.count += 1
            row.last_seen = max(row.last_seen, ts)
            row.first_seen = min(row.first_seen, ts)
            if host:
                row.host = host
            return row
        # neue IP in dieser Stunde: erst prüfen (gegen die bisherigen), dann speichern
        row = Location(
            person_id=person_id,
            device_id=dev_id,
            source=source,
            hour=hour,
            ip=ip,
            net=_net_of(ip, self.networks),
            country=where.get("country"),
            city=where.get("city"),
            lat=where.get("lat"),
            lon=where.get("lon"),
            asn=where.get("asn"),
            as_org=where.get("as_org"),
            host=host,
            first_seen=ts,
            last_seen=ts,
            count=1,
        )
        try:
            self._detect(row, device)
        except Exception:  # pragma: no cover – Erkennung darf das Einlesen nie verhindern
            log.exception("Standort: Erkennung fehlgeschlagen")
        self.db.add(row)
        self._rows[key] = row
        return row

    # ---------- Erkennung ----------

    def _known(self, person_id: int, kind: str, value: Any, now: datetime) -> bool:
        if value in (None, ""):
            return False
        return (
            self.db.scalar(
                select(LocationKnown.id).where(
                    LocationKnown.person_id == person_id,
                    LocationKnown.kind == kind,
                    LocationKnown.value == str(value),
                    LocationKnown.until > now,
                )
            )
            is not None
        )

    def _detect(self, row: Location, device: Device | None) -> None:
        if row.net or _private(row.ip):
            return
        now = row.first_seen
        # frühere Orte der Person (pending Zeilen dieses Durchgangs inklusive)
        self.db.flush()
        prior = list(
            self.db.scalars(
                select(Location)
                .where(Location.person_id == row.person_id, Location.net.is_(None))
                .order_by(Location.last_seen.desc())
                .limit(500)
            )
        )
        prior = [p for p in prior if p.ip != row.ip or p.hour != row.hour]
        if not prior:
            return  # erster bekannter Ort ist nie auffällig
        rules = self.cfg["rules"]
        known_country = self._known(row.person_id, "country", row.country, now)
        known_asn = self._known(row.person_id, "asn", row.asn, now)
        tol = tolerant(row.as_org)

        # unmöglicher Ortswechsel / gleichzeitige Nutzung (nur mit Koordinaten)
        if row.lat is not None and row.lon is not None and not known_country:
            same = [
                p
                for p in prior
                if p.ip != row.ip
                and p.lat is not None
                and p.lon is not None
                and (device is None or p.device_id == device.id)
            ]
            if same:
                p = same[0]
                dist = km(p.lat, p.lon, row.lat, row.lon)
                lenient = tol or tolerant(p.as_org)
                min_km = MIN_KM * (2 if lenient else 1)
                speed_max = self.cfg["speed_kmh"] * (2 if lenient else 1)
                dt = now - p.last_seen
                if dist >= min_km:
                    if device is not None and dt <= CONCURRENT:
                        self._alert(
                            "concurrent",
                            row,
                            device,
                            {
                                "from": place(p),
                                "km": round(dist),
                                "minutes": round(dt.total_seconds() / 60),
                            },
                        )
                    else:
                        hours = max(dt.total_seconds() / 3600, 1 / 60)
                        kmh = dist / hours
                        if kmh > speed_max:
                            self._alert(
                                "travel",
                                row,
                                device,
                                {
                                    "from": place(p),
                                    "km": round(dist),
                                    "kmh": round(kmh),
                                    "minutes": round(dt.total_seconds() / 60),
                                },
                            )

        # neues Land / neuer Netzbetreiber für diese Person
        if (
            row.country
            and not known_country
            and rules.get("country") != "off"
            and any(p.country for p in prior)
            and all(p.country != row.country for p in prior)
        ):
            self._alert("country", row, device, {"country": row.country})
        if (
            row.asn
            and not known_asn
            and not tol
            and not datacenter(row.as_org)
            and rules.get("asn") != "off"
            and any(p.asn for p in prior)
            and all(p.asn != row.asn for p in prior)
        ):
            self._alert("asn", row, device, {"asn": row.asn, "as_org": row.as_org})
        if datacenter(row.as_org) and not known_asn and all(p.asn != row.asn for p in prior):
            self._alert("datacenter", row, device, {"asn": row.asn, "as_org": row.as_org})

    def _alert(self, kind: str, row: Location, device: Device | None, details: dict) -> None:
        action = self.cfg["rules"].get(kind, "show")
        if action == "off":
            return
        since = row.first_seen - DEDUPE
        dup = self.db.scalar(
            select(LocationAlert.id).where(
                LocationAlert.person_id == row.person_id,
                LocationAlert.kind == kind,
                LocationAlert.ip == row.ip,
                LocationAlert.created_at >= since,
            )
        )
        if dup is not None:
            return
        person = self.db.get(Person, row.person_id)
        details = {**details, "to": place(row), "host": row.host, "source": row.source}
        alert = LocationAlert(
            created_at=row.first_seen,
            person_id=row.person_id,
            device_id=device.id if device is not None else None,
            kind=kind,
            action=action,
            ip=row.ip,
            details=details,
        )
        self.db.add(alert)
        self.alerts.append(alert)
        who = person.name if person else "?"
        # „nur anzeigen“: Audit-Eintrag ohne Benachrichtigung; sonst das Ereignis
        # „Auffälliger Standortwechsel“ (Einstellungen › Benachrichtigungen)
        audit.record(
            self.db,
            actor="Standort",
            action="location_alert" if action == "show" else "location_warning",
            target=who,
            details={
                "kind": kind,
                "rule": RULE_LABELS[kind],
                "device": device.name if device else None,
                "place": describe(row),
                **{k: details[k] for k in ("km", "kmh", "minutes") if k in details},
            },
            ip=row.ip,
        )
        if action == "suspend":
            self.suspend(device, row.person_id, f"Standort: {RULE_LABELS[kind]}")

    def suspend(self, device: Device | None, person_id: int, reason: str) -> None:
        """Gerät vorläufig sperren; ohne Gerät (Host-Anmeldung) die Anmeldungen beenden."""
        from tesseract.hostauth import end_person_sessions

        person = self.db.get(Person, person_id)
        if device is not None and device.suspended_at is None:
            device.suspended_at = utcnow()
            device.suspend_reason = reason[:255]
            self.suspended = True
            audit.record(
                self.db,
                actor="Standort",
                action="device_suspended",
                target=f"{person.name if person else '?'} · {device.name}",
                details={"reason": reason},
            )
        end_person_sessions(self.db, person_id)


def describe(loc: Location) -> str:
    if loc.net:
        return loc.net
    parts = [x for x in (loc.city, loc.country) if x]
    if loc.as_org:
        parts.append(loc.as_org)
    return ", ".join(parts) or loc.ip


def tracker(db: Session, g: dict[str, Any], networks=None) -> Tracker:
    return Tracker(db=db, cfg=config(g), networks=networks or [])


def prune(db: Session, days: int) -> int:
    """Wie die Logs: ältere Standorte und Funde löschen, abgelaufene Ausnahmen auch."""
    now = utcnow()
    cutoff = now - timedelta(days=max(1, int(days)))
    n = db.execute(delete(Location).where(Location.last_seen < cutoff)).rowcount or 0
    db.execute(delete(LocationAlert).where(LocationAlert.created_at < cutoff))
    db.execute(delete(LocationKnown).where(LocationKnown.until < now))
    return n


def wipe(db: Session) -> None:
    """Funktion abgeschaltet: alle Standortdaten löschen."""
    db.execute(delete(Location))
    db.execute(delete(LocationAlert))
    db.execute(delete(LocationKnown))


def mark_known(db: Session, alert: LocationAlert, days: int, actor: str) -> list[LocationKnown]:
    """Fund als bekannt markieren: Land bzw. Netzbetreiber des Ziels gelten `days` Tage
    als normal."""
    now = utcnow()
    until = now + timedelta(days=max(1, min(int(days), 365)))
    to = (alert.details or {}).get("to") or {}
    out = []
    for kind, value in (("country", to.get("country")), ("asn", to.get("asn"))):
        if value in (None, ""):
            continue
        if alert.kind in ("asn", "datacenter") and kind == "country":
            continue
        if alert.kind == "country" and kind == "asn":
            continue
        k = LocationKnown(
            person_id=alert.person_id, kind=kind, value=str(value), until=until, created_by=actor
        )
        db.add(k)
        out.append(k)
    alert.status = "known"
    alert.resolved_at = now
    alert.resolved_by = actor
    return out
