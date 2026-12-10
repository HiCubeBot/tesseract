"""Zeitraum der Statistik (#51): feste Bereiche (24h, 7d, 30d) oder ein eigener Ausschnitt.

Ein eigener Ausschnitt kommt als `from`/`to` (ISO-Zeitpunkte) und gilt für die ganze Seite.
Der Vorzeitraum ist gleich lang und liegt direkt davor. Die Feinheit der Zeitreihen passt sich
an: kurze Ausschnitte liefern Minuten- bzw. 5-Minuten-Werte statt Stundenwerten.

Zeitreihen tragen den Bucket-Anfang als `t` (UTC, `2026-11-18T10:05:00Z`).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status

from tesseract.db.models import utcnow

RANGES = {"24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30)}
MINUTE = timedelta(minutes=1)
FIVE = timedelta(minutes=5)
HOUR = timedelta(hours=1)
# kürzester und längster eigener Ausschnitt
MIN_SPAN = timedelta(minutes=5)
MAX_SPAN = timedelta(days=90)


def step_for(span: timedelta) -> timedelta:
    """Feinheit der Zeitreihen: bis 2 h je Minute, bis 8 h je 5 Minuten, sonst stündlich."""
    if span <= timedelta(hours=2):
        return MINUTE
    if span <= timedelta(hours=8):
        return FIVE
    return HOUR


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    # "24h" | "7d" | "30d" | "custom"
    key: str = "24h"

    @property
    def span(self) -> timedelta:
        return self.end - self.start

    @property
    def prev(self) -> datetime:
        """Beginn des Vorzeitraums (gleich lang, direkt davor)."""
        return self.start - self.span

    @property
    def step(self) -> timedelta:
        return step_for(self.span) if self.key == "custom" else HOUR

    @property
    def custom(self) -> bool:
        return self.key == "custom"

    def info(self) -> dict:
        return {
            "range": self.key,
            "from": self.start,
            "to": self.end,
            "step": int(self.step.total_seconds()),
        }


def bucket_key(t: datetime, step: timedelta = HOUR) -> str:
    """Bucket-Anfang als Schlüssel (UTC). Stündlich wie bisher `…T10:00:00Z`."""
    t = t.astimezone(UTC)
    s = int(step.total_seconds())
    t = datetime.fromtimestamp(int(t.timestamp()) // s * s, UTC)
    return t.strftime("%Y-%m-%dT%H:%M:00Z")


def _utc(v: datetime) -> datetime:
    return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)


def window(
    range_: "str | Window" = "24h",
    frm: datetime | None = None,
    to: datetime | None = None,
    now: datetime | None = None,
) -> Window:
    """Zeitraum aus `range` oder `from`/`to`. Ein Window wird unverändert durchgereicht."""
    if isinstance(range_, Window):
        return range_
    now = now or utcnow()
    if frm is None and to is None:
        span = RANGES.get(range_, RANGES["24h"])
        return Window(now - span, now, range_ if range_ in RANGES else "24h")
    bad = status.HTTP_422_UNPROCESSABLE_CONTENT
    if frm is None or to is None:
        raise HTTPException(bad, "„from“ und „to“ gehören zusammen")
    frm, to = _utc(frm), min(_utc(to), now)
    if to - frm < MIN_SPAN:
        raise HTTPException(bad, "Der Zeitraum muss mindestens 5 Minuten lang sein")
    if to - frm > MAX_SPAN:
        raise HTTPException(bad, "Der Zeitraum darf höchstens 90 Tage lang sein")
    return Window(frm, to, "custom")
