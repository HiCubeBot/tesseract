"""Statistik zu Personen (#53): je Person und als Übersicht unter Statistik › Nutzung.

Anfragen kommen über die gemeinsame Abfrage-Schnittstelle (`SqlStore` bzw. Loki/VictoriaLogs,
Feld `person` = Name der Person, `device` = Name des Geräts) – damit funktioniert alles mit
jedem Log-Speicher. Host-Anmeldungen (Personen ohne Zertifikat) stehen im Audit-Log
(`host_login`, `host_login_failed`, Akteur = Name der Person), Geräte und Personen in der
Datenbank.
"""

import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tesseract import timerange as tr
from tesseract.clients import classify
from tesseract.db.models import (
    AuditEntry,
    Device,
    Group,
    Location,
    LocationAlert,
    Person,
    utcnow,
)
from tesseract.hoststats import _buckets, _series, _sum, _with
from tesseract.logstore import HOUR, Sel, denied

DAY = timedelta(days=1)
LOGIN_ACTIONS = ("host_login", "host_login_failed")
# Betriebssystem aus dem User-Agent – grob, reicht für „welches Gerät ist das?“
_OS = [
    ("iOS", re.compile(r"iphone|ipad|ipod|cfnetwork|ios ", re.I)),
    ("Android", re.compile(r"android", re.I)),
    ("Windows", re.compile(r"windows", re.I)),
    ("macOS", re.compile(r"macintosh|mac os x|darwin", re.I)),
    ("ChromeOS", re.compile(r"cros", re.I)),
    ("Linux", re.compile(r"linux|x11", re.I)),
]


def os_of(ua: str | None) -> str | None:
    for name, rx in _OS:
        if ua and rx.search(ua):
            return name
    return None


def _sel(name: str) -> Sel:
    return Sel().add("person", "eq", name).add("reason", "ne", "test")


def _hour_rows(rows) -> list[dict[str, Any]]:
    """Stündliche Werte für die Heatmap (das Frontend rechnet in Ortszeit um)."""
    out: Counter[str] = Counter()
    for _, t, n in rows:
        if t is not None:
            out[tr.bucket_key(t, HOUR)] += int(n)
    return [{"t": t, "n": n} for t, n in sorted(out.items())]


def _logins(db: Session, start: datetime, end: datetime, actor: str | None = None):
    q = select(AuditEntry).where(
        AuditEntry.action.in_(LOGIN_ACTIONS),
        AuditEntry.created_at >= start,
        AuditEntry.created_at < end,
    )
    if actor is not None:
        q = q.where(AuditEntry.actor == actor)
    return list(db.scalars(q))


def _login_summary(entries: list[AuditEntry]) -> dict[str, Any]:
    ok = [e for e in entries if e.action == "host_login"]
    failed = [e for e in entries if e.action == "host_login_failed"]
    methods: Counter[str] = Counter()
    for e in ok:
        # „password+totp“ → beide Faktoren zählen
        for m in str((e.details or {}).get("method") or "password").split("+"):
            methods[m] += 1
    hosts: Counter[str] = Counter(e.target for e in ok)
    return {
        "success": len(ok),
        "failed": len(failed),
        "methods": dict(methods),
        "hosts": [{"host": h, "count": n} for h, n in hosts.most_common(10)],
        "last": max((e.created_at for e in ok), default=None),
    }


def person(store, db: Session, p: Person, range_: "str | tr.Window") -> dict[str, Any]:
    """Statistik einer Person: Verlauf mit Vorzeitraum, Hosts, Geräte, Zeiten, Abgelehnte,
    Host-Anmeldungen und Standorte."""
    w = tr.window(range_)
    step, start, end, prev, span = w.step, w.start, w.end, w.prev, w.span
    base = _sel(p.name)

    cur_rows = store.count(base, start, end, [], step)
    prev_rows = store.count(base, prev, start, [], step)
    requests = _series(cur_rows, start, end, step)
    previous = _series(prev_rows, start, end, step, shift=span)
    bytes_rows = store.total(base, start, end, "size", [], step)
    bytes_series = _series(bytes_rows, start, end, step)
    prev_bytes = _sum(store.total(base, prev, start, "size"))
    den = _with(base, denied())
    denied_rows = store.count(den, start, end, ["reason"], step)
    denied_series = _series(denied_rows, start, end, step)

    # Hosts: Anteil und zuletzt genutzt (letzter Bucket mit Anfragen)
    hosts: dict[str, dict[str, Any]] = {}
    for (h,), t, n in store.count(base, start, end, ["host"], step):
        x = hosts.setdefault(h, {"host": h, "count": 0, "bytes": 0, "last": None})
        x["count"] += int(n)
        if t is not None and (x["last"] is None or t > x["last"]):
            x["last"] = t
    for (h,), _, v in store.total(base, start, end, "size", ["host"]):
        if h in hosts:
            hosts[h]["bytes"] = int(v)
    total = int(_sum(cur_rows))
    for x in hosts.values():
        x["share"] = round(100 * x["count"] / total, 1) if total else 0.0
        if x["last"] is not None:
            x["last"] = x["last"] + step  # Ende des Buckets

    # Geräte: Anfragen, Daten, Betriebssystem und Browser bzw. App aus dem User-Agent
    per_dev: dict[str, dict[str, Any]] = {}
    for (dev, ua), _, n in store.count(base, start, end, ["device", "user_agent"]):
        d = per_dev.setdefault(dev, {"requests": 0, "agents": Counter()})
        d["requests"] += int(n)
        d["agents"][ua] += int(n)
    dev_bytes = {k[0]: int(v) for k, _, v in store.total(base, start, end, "size", ["device"])}
    devices = []
    known = {d.name: d for d in p.devices}
    for name in sorted(
        set(per_dev) | set(known), key=lambda n: -per_dev.get(n, {}).get("requests", 0)
    ):
        d = per_dev.get(name, {"requests": 0, "agents": Counter()})
        top = d["agents"].most_common(1)[0][0] if d["agents"] else None
        kind, client = classify(top) if top else (None, None)
        dev = known.get(name)
        devices.append(
            {
                "id": dev.id if dev else None,
                "name": name or "?",
                "platform": dev.platform if dev else None,
                "status": dev.status if dev else None,
                "suspended": bool(dev and dev.suspended_at),
                "requests": d["requests"],
                "bytes": dev_bytes.get(name, 0),
                "last_seen": dev.last_seen_at if dev else None,
                "os": os_of(top),
                "client": client,
                "client_kind": kind,
            }
        )

    # Abgelehnt nach Grund
    reasons: Counter[str] = Counter()
    for (reason,), _, n in denied_rows:
        reasons[reason] += int(n)

    # Host-Anmeldungen (auch Fehlversuche: falsches Passwort bzw. TOTP)
    logins = _login_summary(_logins(db, start, end, p.name))

    # Standorte (#52): Länder und Warnungen im Zeitraum
    countries: Counter[str] = Counter()
    for c, n in db.execute(
        select(Location.country, func.sum(Location.count))
        .where(Location.person_id == p.id, Location.last_seen >= start, Location.first_seen < end)
        .group_by(Location.country)
    ):
        countries[c or ""] += int(n or 0)
    alerts = (
        db.scalar(
            select(func.count())
            .select_from(LocationAlert)
            .where(LocationAlert.person_id == p.id, LocationAlert.status == "open")
        )
        or 0
    )

    hourly = []
    for i, b in enumerate(_buckets(start, end, step)):
        hourly.append(
            {
                "t": tr.bucket_key(b, step),
                "requests": int(requests[i]),
                "previous": int(previous[i]),
                "bytes": int(bytes_series[i]),
                "denied": int(denied_series[i]),
            }
        )
    return {
        "person": {"id": p.id, "name": p.name},
        **w.info(),
        "since": start,
        "requests": {"total": total, "previous": int(_sum(prev_rows))},
        "bytes": {"out": int(_sum(bytes_rows)), "previous": int(prev_bytes)},
        "denied": {"total": int(sum(reasons.values())), "reasons": dict(reasons)},
        "hourly": hourly,
        "heat": _hour_rows(store.count(base, start, end, [], HOUR)),
        "hosts": sorted(hosts.values(), key=lambda x: -x["count"]),
        "devices": devices,
        "logins": logins,
        "locations": {
            "countries": [{"country": c, "count": n} for c, n in countries.most_common() if c][:10],
            "open_alerts": int(alerts),
        },
    }


def people(
    store,
    db: Session,
    range_: "str | tr.Window",
    group_id: int | None = None,
    inactive_days: int = 30,
) -> dict[str, Any]:
    """Übersicht: aktive Personen je Tag und Woche, neue Personen und Geräte, ungenutzte Geräte,
    bald ablaufende Zertifikate, Host-Anmeldungen und Ranking (optional nur eine Gruppe)."""
    w = tr.window(range_)
    start, end = w.start, w.end
    now = utcnow()
    persons = list(db.scalars(select(Person).order_by(Person.name)))
    group: Group | None = db.get(Group, group_id) if group_id else None
    members = {p.name for p in group.persons} if group else None

    def keep(name: str) -> bool:
        return members is None or name in members

    known = Sel().add("reason", "ne", "test").add("person", "re", ".+")

    # aktive Personen je Tag: mit Gerät (Logs) oder Host-Anmeldung (Audit)
    per_day: dict[str, set[str]] = defaultdict(set)
    for (name,), t, _n in store.count(known, start, end, ["person"], DAY):
        if t is not None and name and keep(name):
            per_day[t.strftime("%Y-%m-%d")].add(name)
    logins = _logins(db, start, end)
    for e in logins:
        if e.action == "host_login" and e.actor != "host-login" and keep(e.actor):
            per_day[e.created_at.strftime("%Y-%m-%d")].add(e.actor)
    days = []
    d = start.replace(hour=0, minute=0, second=0, microsecond=0)
    while d < end:
        key = d.strftime("%Y-%m-%d")
        days.append({"day": key, "active": len(per_day.get(key, ()))})
        d += DAY
    weeks: dict[str, set[str]] = defaultdict(set)
    for key, names in per_day.items():
        y, wk, _ = datetime.strptime(key, "%Y-%m-%d").isocalendar()
        weeks[f"{y}-W{wk:02d}"] |= names
    active_all = set().union(*per_day.values()) if per_day else set()

    # Ranking: Anfragen und Daten je Person
    req: Counter[str] = Counter()
    for (name,), _, n in store.count(known, start, end, ["person"]):
        if name and keep(name):
            req[name] += int(n)
    data: Counter[str] = Counter()
    for (name,), _, v in store.total(known, start, end, "size", ["person"]):
        if name and keep(name):
            data[name] += int(v)
    ids = {p.name: p.id for p in persons}
    ranking = [
        {"id": ids.get(n), "person": n, "requests": c, "bytes": data.get(n, 0)}
        for n, c in req.most_common(25)
    ]

    in_group = [p for p in persons if keep(p.name)]
    devices = [dv for p in in_group for dv in p.devices]

    # neue Personen und Geräte im Zeitraum
    new_persons = [p for p in in_group if start <= p.created_at < end]
    new_devices = [dv for dv in devices if start <= dv.created_at < end]

    # ungenutzt seit X Tagen: aktive Geräte und Personen ohne Zugriff und ohne Anmeldung
    cutoff = now - timedelta(days=max(1, inactive_days))
    last_login: dict[str, datetime] = {}
    for actor, last in db.execute(
        select(AuditEntry.actor, func.max(AuditEntry.created_at))
        .where(AuditEntry.action == "host_login")
        .group_by(AuditEntry.actor)
    ):
        last_login[actor] = last
    idle_devices = [
        _dev_out(dv)
        for dv in devices
        if dv.status == "active" and (dv.last_seen_at or dv.created_at) < cutoff
    ]
    idle_persons = []
    for p in in_group:
        if p.disabled:
            continue
        seen = [dv.last_seen_at for dv in p.devices if dv.last_seen_at]
        if p.name in last_login:
            seen.append(last_login[p.name])
        last = max(seen, default=None)
        if (last or p.created_at) < cutoff:
            idle_persons.append({"id": p.id, "person": p.name, "last": last})

    # Zertifikate, die in 30 Tagen ablaufen, mit letzter Nutzung
    soon = now + timedelta(days=30)
    expiring = sorted(
        (
            _dev_out(dv)
            for dv in devices
            if dv.status == "active" and not dv.unlimited and dv.not_after <= soon
        ),
        key=lambda x: x["not_after"],
    )

    # Host-Anmeldungen: Erfolg, Fehlversuche, Faktoren, je Person
    logins_in = [e for e in logins if members is None or e.actor in members]
    per_person: dict[str, Counter[str]] = defaultdict(Counter)
    for e in logins_in:
        per_person[e.actor][e.action] += 1
    login_rows = sorted(
        (
            {
                "id": ids.get(a),
                "person": a,
                "success": c["host_login"],
                "failed": c["host_login_failed"],
            }
            for a, c in per_person.items()
        ),
        key=lambda x: -(x["success"] + x["failed"]),
    )[:25]

    return {
        **w.info(),
        "since": start,
        "group": {"id": group.id, "name": group.name} if group else None,
        "groups": [
            {"id": g.id, "name": g.name} for g in db.scalars(select(Group).order_by(Group.name))
        ],
        "persons": len(in_group),
        "active": len(active_all),
        "days": days,
        "weeks": [{"week": k, "active": len(v)} for k, v in sorted(weeks.items())],
        "new_persons": [{"id": p.id, "person": p.name, "at": p.created_at} for p in new_persons],
        "new_devices": [_dev_out(dv) for dv in new_devices],
        "inactive_days": inactive_days,
        "idle_devices": sorted(idle_devices, key=lambda x: x["last_seen"] or x["created_at"])[:50],
        "idle_persons": idle_persons[:50],
        "expiring": expiring[:50],
        "logins": {**_login_summary(logins_in), "persons": login_rows},
        "ranking": ranking,
    }


def _dev_out(dv: Device) -> dict[str, Any]:
    return {
        "id": dv.id,
        "name": dv.name,
        "person_id": dv.person_id,
        "person": dv.person.name,
        "platform": dv.platform,
        "created_at": dv.created_at,
        "last_seen": dv.last_seen_at,
        "not_after": dv.not_after,
    }
