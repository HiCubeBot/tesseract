"""Wartungsfenster für den Uptime-Monitor (#54): Zeiten, in denen ein Host nicht melden soll.

Ein Fenster ist entweder
- **wiederkehrend** (`kind="weekly"`): an den Wochentagen `days` (0 = Montag … 6 = Sonntag,
  leer = täglich) von `start` bis `end` (HH:MM). Ist `end` nicht nach `start`, endet das Fenster
  am Folgetag (über Mitternacht, z. B. 23:30–01:00). Der Wochentag ist der des Beginns.
- **einmalig** (`kind="once"`): `start` bis `end` als Datum und Uhrzeit (YYYY-MM-DDTHH:MM).

Alle Zeiten gelten in der Zeitzone des Controllers (TESSERACT_TIMEZONE, sonst TZ, sonst UTC) als
Ortszeit – bei der Zeitumstellung verschiebt sich das Fenster mit (täglich 00:00–00:45 bleibt
00:00–00:45 Ortszeit). Fällt ein Zeitpunkt in die Lücke der Sommerzeit-Umstellung, gilt die
Uhrzeit nach dem Muster von zoneinfo (fold=0, also die Zeit vor der Umstellung).

Im Fenster prüft der Monitor weiter, meldet aber nichts; ein Ausfall zählt als „Wartung“. Die
Nachfrist (`grace`, Minuten) verlängert jedes Fenster.
"""

import logging
import os
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

log = logging.getLogger("tesseract.monitorwindows")

MAX_WINDOWS = 20
MAX_GRACE = 120


@lru_cache(maxsize=8)
def _zone(name: str) -> tzinfo:
    if not name:
        return UTC
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        log.warning("Unbekannte Zeitzone %r – nehme UTC", name)
        return UTC


def controller_tz() -> tzinfo:
    """Zeitzone des Controllers: TESSERACT_TIMEZONE, sonst TZ, sonst UTC."""
    name = os.environ.get("TESSERACT_TIMEZONE") or os.environ.get("TZ") or ""
    return _zone(name.strip().lstrip(":"))


def tz_name(tz: tzinfo | None = None) -> str:
    tz = tz or controller_tz()
    return getattr(tz, "key", None) or ("UTC" if tz is UTC else str(tz))


def parse_hm(v: str) -> time:
    h, m = v.split(":")
    return time(int(h), int(m))


def parse_local(v: str) -> datetime:
    return datetime.strptime(v, "%Y-%m-%dT%H:%M")


def validate(w: dict[str, Any]) -> dict[str, Any]:
    """Fenster prüfen und normalisieren (ValueError bei Fehlern)."""
    kind = w.get("kind")
    note = str(w.get("note") or "").strip()[:100]
    start, end = str(w.get("start") or ""), str(w.get("end") or "")
    if kind == "weekly":
        try:
            s, e = parse_hm(start), parse_hm(end)
        except ValueError:
            raise ValueError("Uhrzeit im Format HH:MM angeben") from None
        if s == e:
            raise ValueError("Beginn und Ende dürfen nicht gleich sein")
        days = sorted({int(d) for d in w.get("days") or []})
        if any(d < 0 or d > 6 for d in days):
            raise ValueError("Wochentag 0 (Montag) bis 6 (Sonntag)")
        if len(days) == 7:
            days = []
        return {
            "kind": "weekly",
            "days": days,
            "start": s.strftime("%H:%M"),
            "end": e.strftime("%H:%M"),
            "note": note,
        }
    if kind == "once":
        try:
            s, e = parse_local(start[:16]), parse_local(end[:16])
        except ValueError:
            raise ValueError("Datum und Uhrzeit im Format JJJJ-MM-TTTHH:MM angeben") from None
        if e <= s:
            raise ValueError("Das Ende muss nach dem Beginn liegen")
        if e - s > timedelta(days=31):
            raise ValueError("Ein einmaliges Fenster dauert höchstens 31 Tage")
        return {
            "kind": "once",
            "days": [],
            "start": s.strftime("%Y-%m-%dT%H:%M"),
            "end": e.strftime("%Y-%m-%dT%H:%M"),
            "note": note,
        }
    raise ValueError("Art: wiederkehrend oder einmalig")


@dataclass(frozen=True)
class Span:
    start: datetime  # UTC
    end: datetime  # UTC, ohne Nachfrist
    note: str


def _utc(d: date, t: time, tz: tzinfo) -> datetime:
    return datetime.combine(d, t).replace(tzinfo=tz).astimezone(UTC)


def spans(windows: list[dict[str, Any]], frm: datetime, to: datetime, tz: tzinfo) -> list[Span]:
    """Alle Vorkommen, die [frm, to) berühren, nach Beginn sortiert (Zeiten in UTC)."""
    frm, to = frm.astimezone(UTC), to.astimezone(UTC)
    out: list[Span] = []
    first = frm.astimezone(tz).date() - timedelta(days=1)
    last = to.astimezone(tz).date()
    for w in windows or []:
        note = w.get("note") or ""
        try:
            if w.get("kind") == "once":
                s = parse_local(w["start"]).replace(tzinfo=tz).astimezone(UTC)
                e = parse_local(w["end"]).replace(tzinfo=tz).astimezone(UTC)
                if s < to and e > frm:
                    out.append(Span(s, e, note))
                continue
            st, en = parse_hm(w["start"]), parse_hm(w["end"])
        except (KeyError, ValueError):
            continue
        days = set(w.get("days") or [])
        d = first
        while d <= last:
            if not days or d.weekday() in days:
                s = _utc(d, st, tz)
                e = _utc(d + timedelta(days=1) if en <= st else d, en, tz)
                if s < to and e > frm and e > s:
                    out.append(Span(s, e, note))
            d += timedelta(days=1)
    out.sort(key=lambda x: (x.start, x.end))
    return out


def active(
    windows: list[dict[str, Any]],
    now: datetime,
    tz: tzinfo | None = None,
    grace: int = 0,
) -> Span | None:
    """Fenster, in dem `now` liegt (mit Nachfrist). Aneinander anschließende oder überlappende
    Fenster werden zusammengefasst; `end` ist dann das Ende des letzten (ohne Nachfrist)."""
    if not windows:
        return None
    tz = tz or controller_tz()
    pad = timedelta(minutes=max(0, grace))
    now = now.astimezone(UTC)
    found = [s for s in spans(windows, now - pad, now + timedelta(days=2), tz) if s.start <= now]
    hit = next((s for s in found if now < s.end + pad), None)
    if hit is None:
        return None
    end, note = hit.end, hit.note
    # Anschluss: nächstes Fenster beginnt vor dem Ende (samt Nachfrist) des aktuellen
    for s in spans(windows, now, now + timedelta(days=8), tz):
        if s.start <= end + pad and s.end > end:
            end = s.end
    return Span(hit.start, end, note)


def upcoming(
    windows: list[dict[str, Any]],
    now: datetime,
    tz: tzinfo | None = None,
    limit: int = 5,
    days: int = 14,
) -> list[Span]:
    """Die nächsten Fenster (auch ein laufendes) in den kommenden `days` Tagen."""
    tz = tz or controller_tz()
    now = now.astimezone(UTC)
    return [s for s in spans(windows, now, now + timedelta(days=days), tz) if s.end > now][:limit]


def span_out(s: Span | None, grace: int = 0) -> dict[str, Any] | None:
    if s is None:
        return None
    return {
        "start": s.start,
        "end": s.end,
        "until": s.end + timedelta(minutes=max(0, grace)),
        "note": s.note,
    }
