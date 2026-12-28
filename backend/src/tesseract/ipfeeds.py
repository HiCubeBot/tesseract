"""IP-Listen aus dem Netz für die Einordnung der Anfragen (optional, einzeln einschaltbar).

- **bots:** Adressen, die Betreiber für ihre Crawler veröffentlichen (Google, OpenAI …). Damit
  lässt sich prüfen, ob ein „Googlebot“ wirklich einer ist – der User-Agent ist frei wählbar.
- **flag:** Adressen, die durch Angriffe oder Missbrauch aufgefallen sind.
- **datacenter:** Netze von Rechenzentren und Cloud-Anbietern.

Die Listen kennzeichnen nur, sie sperren nichts. Standard ist aus: Ohne Auswahl geht keine
Anfrage nach außen. Abgelegt unter `<data_dir>/ipfeeds/`, täglich erneuert; schlägt das fehl,
gilt die letzte Fassung weiter.
"""

import asyncio
import ipaddress
import json
import logging
from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from tesseract.services import get_general

log = logging.getLogger("tesseract.ipfeeds")

MAX_SIZE = 20 * 1024 * 1024
MAX_AGE = timedelta(hours=24)
CHECK_EVERY = 3600.0


class FeedError(Exception):
    pass


@dataclass(frozen=True)
class Feed:
    key: str
    kind: str  # bots | flag | datacenter
    label: str
    urls: tuple[str, ...]


_G = "https://developers.google.com/static/crawling/ipranges/"
_FIREHOL = "https://raw.githubusercontent.com/firehol/blocklist-ipsets/master/"
FEEDS = (
    Feed(
        "google",
        "bots",
        "Google",
        (
            _G + "common-crawlers.json",
            _G + "special-crawlers.json",
            _G + "user-triggered-fetchers-google.json",
        ),
    ),
    Feed("bing", "bots", "Bing", ("https://www.bing.com/toolbox/bingbot.json",)),
    Feed("apple", "bots", "Applebot", ("https://search.developer.apple.com/applebot.json",)),
    Feed("duckduckgo", "bots", "DuckDuckGo", ("https://duckduckgo.com/duckduckbot.json",)),
    Feed(
        "openai",
        "bots",
        "OpenAI",
        (
            "https://openai.com/gptbot.json",
            "https://openai.com/searchbot.json",
            "https://openai.com/chatgpt-user.json",
        ),
    ),
    Feed(
        "perplexity",
        "bots",
        "Perplexity",
        (
            "https://www.perplexity.ai/perplexitybot.json",
            "https://www.perplexity.ai/perplexity-user.json",
        ),
    ),
    Feed("commoncrawl", "bots", "Common Crawl", ("https://index.commoncrawl.org/ccbot.json",)),
    Feed(
        "spamhaus",
        "flag",
        "Spamhaus DROP",
        (
            "https://www.spamhaus.org/drop/drop_v4.json",
            "https://www.spamhaus.org/drop/drop_v6.json",
        ),
    ),
    Feed("firehol", "flag", "FireHOL Level 1", (_FIREHOL + "firehol_level1.netset",)),
    Feed("blocklist_de", "flag", "Blocklist.de", ("https://lists.blocklist.de/lists/all.txt",)),
    Feed("tor", "flag", "Tor-Ausgang", ("https://check.torproject.org/torbulkexitlist",)),
    Feed(
        "datacenter",
        "datacenter",
        "Rechenzentren",
        ("https://raw.githubusercontent.com/X4BNet/lists_vpn/main/output/datacenter/ipv4.txt",),
    ),
)
BY_KEY = {f.key: f for f in FEEDS}


# ---------- Netze ----------


class NetSet:
    """Viele Netze, schnell durchsuchbar (sortierte, zusammengefasste Bereiche)."""

    def __init__(self, nets: Iterable[Any]):
        nets = list(nets)
        self.ranges: dict[int, tuple[list[int], list[int]]] = {}
        self.nets: list[Any] = []
        for v in (4, 6):
            merged = list(ipaddress.collapse_addresses(n for n in nets if n.version == v))
            self.nets += merged
            self.ranges[v] = (
                [int(n.network_address) for n in merged],
                [int(n.broadcast_address) for n in merged],
            )

    def __len__(self) -> int:
        return len(self.nets)

    def __contains__(self, ip: Any) -> bool:
        starts, ends = self.ranges[ip.version]
        i = bisect_right(starts, int(ip)) - 1
        return i >= 0 and int(ip) <= ends[i]


def parse(text: str) -> list[Any]:
    """JSON mit `prefixes`, JSON je Zeile mit `cidr` (Spamhaus) oder eine Adresse je Zeile."""
    raw: list[str] = []
    try:
        data = json.loads(text)
        if isinstance(data, dict) and isinstance(data.get("prefixes"), list):
            for p in data["prefixes"]:
                raw += [p[k] for k in ("ipv4Prefix", "ipv6Prefix") if p.get(k)]
    except (ValueError, AttributeError, TypeError):
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    raw.append(str(json.loads(line).get("cidr") or ""))
                except ValueError:
                    continue
            else:
                raw.append(line.split("#")[0].split(";")[0].strip())
    out = []
    for r in raw:
        try:
            net = ipaddress.ip_network(r, strict=False)
        except ValueError:
            continue
        if net.prefixlen:  # „alles“ ist nie eine sinnvolle Angabe
            out.append(net)
    return out


# ---------- Ablage und Download ----------


def _dir(settings) -> Path:
    return Path(settings.data_dir) / "ipfeeds"


def _meta(settings, key: str) -> dict[str, Any]:
    try:
        return json.loads((_dir(settings) / f"{key}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _get(c: httpx.Client, url: str) -> str:
    try:
        with c.stream("GET", url) as r:
            if r.status_code != 200:
                raise FeedError(f"{r.url.host} antwortet {r.status_code}")
            data = bytearray()
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > MAX_SIZE:
                    raise FeedError("Liste ist unerwartet groß")
    except httpx.HTTPError as e:
        raise FeedError(f"nicht erreichbar: {e or type(e).__name__}") from e
    return data.decode("utf-8", "replace")


def download(settings, feed: Feed, transport: httpx.BaseTransport | None = None) -> NetSet:
    nets: list[Any] = []
    with httpx.Client(transport=transport, timeout=30.0, follow_redirects=True) as c:
        for url in feed.urls:
            found = parse(_get(c, url))
            if not found:
                raise FeedError("keine Adressen in der Antwort")
            nets += found
    result = NetSet(nets)
    d = _dir(settings)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / f"{feed.key}.part"
    tmp.write_text("\n".join(str(n) for n in result.nets), encoding="utf-8")
    tmp.replace(d / f"{feed.key}.txt")
    info = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "count": len(result)}
    (d / f"{feed.key}.json").write_text(json.dumps(info), encoding="utf-8")
    return result


class Feeds:
    """Geladene Listen (`app.state.ip_feeds`). `sets` wird immer als Ganzes ersetzt."""

    def __init__(self, sets: dict[str, NetSet] | None = None) -> None:
        self.sets: dict[str, NetSet] = sets or {}
        self.errors: dict[str, str] = {}

    def refresh(self, settings, enabled: list[str], transport=None, force: bool = False) -> None:
        """Eingeschaltete Listen laden: aus der Ablage, wenn frisch genug, sonst aus dem Netz."""
        sets = {k: v for k, v in self.sets.items() if k in enabled}
        errors: dict[str, str] = {}
        for key in enabled:
            feed = BY_KEY.get(key)
            if feed is None:
                continue
            at = _meta(settings, key).get("at")
            fresh = bool(at) and datetime.now(UTC) - datetime.fromisoformat(at) < MAX_AGE
            if key not in sets:
                try:
                    text = (_dir(settings) / f"{key}.txt").read_text(encoding="utf-8")
                    sets[key] = NetSet(parse(text))
                except OSError:
                    fresh = False
            if fresh and not force:
                continue
            try:
                sets[key] = download(settings, feed, transport)
            except FeedError as e:
                errors[key] = str(e)
                log.warning("IP-Liste %s: %s", feed.label, e)
        self.sets, self.errors = sets, errors

    def status(self, settings, enabled: list[str]) -> list[dict[str, Any]]:
        out = []
        for f in FEEDS:
            on = f.key in enabled
            m = _meta(settings, f.key) if on else {}
            out.append(
                {
                    "key": f.key,
                    "kind": f.kind,
                    "label": f.label,
                    "source": httpx.URL(f.urls[0]).host,
                    "enabled": on,
                    "count": len(self.sets[f.key]) if f.key in self.sets else None,
                    "updated_at": m.get("at"),
                    "error": self.errors.get(f.key),
                }
            )
        return out


async def watch(app, interval: float = CHECK_EVERY) -> None:
    while True:
        try:
            with app.state.db.sessionmaker() as db:
                enabled = list(get_general(db)["ip_feeds"])
            if enabled or app.state.ip_feeds.sets:
                await asyncio.to_thread(
                    app.state.ip_feeds.refresh,
                    app.state.settings,
                    enabled,
                    app.state.ip_feeds_transport,
                )
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover – die Schleife darf nie sterben
            log.exception("IP-Listen: Fehler")
        await asyncio.sleep(interval)
