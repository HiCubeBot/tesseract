"""Wer fragt an? Einordnung der Anfragen nach Art, Dienst und Firma.

Grundlage sind User-Agent, Netzbetreiber (ASN) und – wenn eingeschaltet – die IP-Listen aus
`ipfeeds`. Eingeordnet wird beim Abfragen, nicht beim Speichern: Neue Regeln und Listen gelten
damit auch für alte Einträge, und es geht mit jedem Log-Speicher.

Reihenfolge je Anfrage:
1. Bekannter Bot im User-Agent. Gibt es dazu eine Liste des Betreibers und die Adresse steht
   nicht darin, ist es eine Fälschung (`fake`).
2. Browser-Kennung, aber Adresse aus einer Crawler-Liste → Bot dieses Betreibers.
3. Apps und Werkzeuge (Nextcloud, curl …), sonstige Bots.
4. Browser aus einem Rechenzentrum → `datacenter` (VPN oder Skript), sonst `browser`.
"""

import ipaddress
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

from tesseract import clients
from tesseract import timerange as tr
from tesseract.ipfeeds import BY_KEY, Feeds
from tesseract.locations import datacenter
from tesseract.logstore import DENIED, Sel

CATEGORIES = (
    "browser",
    "app",
    "ai",
    "search",
    "seo",
    "social",
    "monitoring",
    "scanner",
    "fake",
    "bot",
    "datacenter",
)


@dataclass(frozen=True)
class Rule:
    category: str
    name: str
    company: str
    rx: re.Pattern[str]
    # Liste des Betreibers in `ipfeeds`, mit der sich die Kennung prüfen lässt
    feed: str = ""
    # eigene Netze des Betreibers (nur zur Bestätigung, wenn keine Liste da ist)
    asns: tuple[int, ...] = ()


def _r(category: str, name: str, company: str, rx: str, feed: str = "", *asns: int) -> Rule:
    return Rule(category, name, company, re.compile(rx, re.I), feed, asns)


# Reihenfolge zählt: spezifische Namen vor allgemeinen
RULES = (
    # KI: Training, Suche und Abrufe im Auftrag von Nutzern
    _r("ai", "GPTBot", "OpenAI", r"gptbot", "openai"),
    _r("ai", "OAI-SearchBot", "OpenAI", r"oai-searchbot", "openai"),
    _r("ai", "ChatGPT", "OpenAI", r"chatgpt-user|chatgpt", "openai"),
    _r("ai", "Claude", "Anthropic", r"claude-user|claude-searchbot|claude-web"),
    _r("ai", "ClaudeBot", "Anthropic", r"claudebot|anthropic-ai"),
    _r("ai", "Perplexity", "Perplexity", r"perplexitybot|perplexity-user", "perplexity"),
    _r("ai", "Applebot-Extended", "Apple", r"applebot-extended", "apple"),
    _r("ai", "GoogleOther", "Google", r"googleother|google-cloudvertexbot", "google"),
    _r("ai", "CCBot", "Common Crawl", r"ccbot", "commoncrawl"),
    _r("ai", "Meta AI", "Meta", r"meta-externalagent|meta-externalfetcher|facebookbot", "", 32934),
    _r("ai", "Bytespider", "ByteDance", r"bytespider|tiktokspider"),
    _r("ai", "Amazonbot", "Amazon", r"amazonbot|amzn-searchbot"),
    _r("ai", "Mistral", "Mistral AI", r"mistralai"),
    _r("ai", "DuckAssistBot", "DuckDuckGo", r"duckassistbot"),
    _r("ai", "Cohere", "Cohere", r"cohere-"),
    _r("ai", "Diffbot", "Diffbot", r"diffbot"),
    _r("ai", "YouBot", "You.com", r"youbot"),
    _r("ai", "Webz.io", "Webz.io", r"omgili|webzio"),
    _r("ai", "ImagesiftBot", "Hive", r"imagesiftbot"),
    _r("ai", "Timpibot", "Timpi", r"timpibot"),
    _r("ai", "AI2Bot", "Allen Institute for AI", r"ai2bot"),
    # Suchmaschinen
    _r(
        "search",
        "Googlebot",
        "Google",
        r"googlebot|google-inspectiontool|storebot-google|adsbot-google|mediapartners-google"
        r"|apis-google|google-read-aloud|google-site-verification|feedfetcher-google",
        "google",
    ),
    _r("search", "Bingbot", "Microsoft", r"bingbot|bingpreview|adidxbot|msnbot", "bing"),
    _r("search", "DuckDuckBot", "DuckDuckGo", r"duckduckbot|duckduckgo-favicons", "duckduckgo"),
    _r("search", "Applebot", "Apple", r"applebot", "apple"),
    _r("search", "YandexBot", "Yandex", r"yandex\w*(bot|images|metrika)|yandexbot", "", 13238),
    _r("search", "Baiduspider", "Baidu", r"baiduspider"),
    _r("search", "PetalBot", "Huawei", r"petalbot|aspiegelbot"),
    _r("search", "SeznamBot", "Seznam", r"seznambot"),
    _r("search", "Qwantbot", "Qwant", r"qwantbot|qwantify"),
    _r("search", "MojeekBot", "Mojeek", r"mojeekbot"),
    _r("search", "Sogou", "Sogou", r"sogou"),
    # SEO und Marktforschung
    _r("seo", "AhrefsBot", "Ahrefs", r"ahrefs"),
    _r("seo", "SemrushBot", "Semrush", r"semrush|splitsignalbot"),
    _r("seo", "MJ12bot", "Majestic", r"mj12bot"),
    _r("seo", "DotBot", "Moz", r"dotbot|rogerbot"),
    _r("seo", "DataForSeoBot", "DataForSEO", r"dataforseo"),
    _r("seo", "SERanking", "SE Ranking", r"seranking|serankingbacklinksbot"),
    _r("seo", "Barkrowler", "Babbar", r"barkrowler"),
    _r("seo", "BLEXBot", "SEO PowerSuite", r"blexbot"),
    _r("seo", "Screaming Frog", "Screaming Frog", r"screaming frog"),
    _r("seo", "serpstatbot", "Serpstat", r"serpstat"),
    # Linkvorschau in sozialen Netzen und Messengern
    _r("social", "Facebook", "Meta", r"facebookexternalhit|facebookcatalog", "", 32934),
    _r("social", "WhatsApp", "Meta", r"^whatsapp/"),
    _r("social", "X (Twitter)", "X", r"twitterbot"),
    _r("social", "LinkedIn", "Microsoft", r"linkedinbot"),
    _r("social", "Slack", "Slack", r"slackbot|slack-imgproxy"),
    _r("social", "Discord", "Discord", r"discordbot"),
    _r("social", "Telegram", "Telegram", r"telegrambot"),
    _r("social", "Pinterest", "Pinterest", r"pinterest(bot)?/"),
    _r("social", "Reddit", "Reddit", r"redditbot"),
    _r("social", "Skype/Teams", "Microsoft", r"skypeuripreview"),
    _r("social", "Mastodon", "Mastodon", r"mastodon/"),
    # Überwachung
    _r("monitoring", "Uptime Kuma", "", r"uptime-?kuma"),
    _r("monitoring", "UptimeRobot", "UptimeRobot", r"uptimerobot"),
    _r("monitoring", "Pingdom", "Pingdom", r"pingdom"),
    _r("monitoring", "StatusCake", "StatusCake", r"statuscake"),
    _r("monitoring", "Better Stack", "Better Stack", r"better ?(uptime|stack)"),
    _r("monitoring", "Site24x7", "Zoho", r"site24x7"),
    _r("monitoring", "Checkly", "Checkly", r"checkly"),
    _r("monitoring", "Prometheus", "", r"prometheus|blackbox[- _]exporter"),
    _r("monitoring", "Let\u2019s Encrypt", "Let\u2019s Encrypt", r"letsencrypt\.org"),
    # Scanner: suchen das ganze Netz nach Diensten und Lücken ab
    _r("scanner", "Censys", "Censys", r"censys"),
    _r("scanner", "Shodan", "Shodan", r"shodan"),
    _r("scanner", "Palo Alto Networks", "Palo Alto Networks", r"expanse|paloaltonetworks"),
    _r("scanner", "InternetMeasurement", "driftnet.io", r"internet-?measurement|driftnet"),
    _r("scanner", "LeakIX", "LeakIX", r"leakix|l9(explore|tcpid|scan)"),
    _r("scanner", "ONYPHE", "ONYPHE", r"onyphe"),
    _r("scanner", "ModatScanner", "Modat", r"modatscanner"),
    _r("scanner", "CMS-Checker", "", r"cms-checker|wpscan|joomscan"),
    _r(
        "scanner",
        "Angriffswerkzeug",
        "",
        r"zgrab|masscan|nmap|nuclei|nikto|sqlmap|gobuster|dirbuster|feroxbuster|\bffuf\b|wfuzz"
        r"|hydra|acunetix|nessus|openvas|jorgee|libredtail|\bmozi\b",
    ),
)
_BY_FEED = {
    "google": ("search", "Google", "Google"),
    "bing": ("search", "Bing", "Microsoft"),
    "apple": ("search", "Applebot", "Apple"),
    "duckduckgo": ("search", "DuckDuckGo", "DuckDuckGo"),
    "openai": ("ai", "OpenAI", "OpenAI"),
    "perplexity": ("ai", "Perplexity", "Perplexity"),
    "commoncrawl": ("ai", "Common Crawl", "Common Crawl"),
}


@dataclass(frozen=True)
class Origin:
    category: str
    name: str
    company: str
    # True = Adresse gehört dem Betreiber, False = nicht, None = nicht prüfbar
    verified: bool | None = None


class Classifier:
    """Ordnet Anfragen ein und merkt sich Ergebnisse (eine Instanz je Auswertung)."""

    def __init__(self, feeds: Feeds | None = None) -> None:
        self.sets = dict(feeds.sets) if feeds else {}
        self._ips: dict[str, frozenset[str]] = {}
        self._agents: dict[str, tuple[Rule | None, tuple[str, str]]] = {}

    def lists(self, ip: str) -> frozenset[str]:
        """Auf welchen Listen steht die Adresse? Private Adressen auf keiner."""
        hit = self._ips.get(ip)
        if hit is None:
            try:
                a = ipaddress.ip_address(ip)
            except ValueError:
                a = None
            hit = frozenset(
                k for k, s in self.sets.items() if a is not None and a.is_global and a in s
            )
            self._ips[ip] = hit
        return hit

    def flags(self, ip: str) -> list[str]:
        return [k for k in sorted(self.lists(ip)) if BY_KEY[k].kind == "flag"]

    def _agent(self, ua: str) -> tuple[Rule | None, tuple[str, str]]:
        hit = self._agents.get(ua)
        if hit is None:
            rule = next((r for r in RULES if r.rx.search(ua)), None)
            hit = self._agents[ua] = (rule, clients.classify(ua))
        return hit

    def classify(self, ip: str, ua: str, asn: int | None = None, as_org: str = "") -> Origin:
        rule, (kind, name) = self._agent(ua or "")
        lists = self.lists(ip)
        if rule is not None:
            verified: bool | None = None
            if rule.feed and rule.feed in self.sets and _public(ip):
                verified = rule.feed in lists
            elif asn and asn in rule.asns:
                verified = True
            if verified is False:
                return Origin("fake", rule.name, as_org, False)
            return Origin(rule.category, rule.name, rule.company or as_org, verified)
        for key in lists:
            if key in _BY_FEED:
                category, name, company = _BY_FEED[key]
                return Origin(category, name, company, True)
        if kind != "browser":
            return Origin(kind, name, as_org)
        if "datacenter" in lists or datacenter(as_org):
            return Origin("datacenter", name, as_org)
        return Origin("browser", name, as_org)


def _public(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


@dataclass
class _Sum:
    count: int = 0
    denied: int = 0
    ips: set[str] = field(default_factory=set)

    def add(self, ip: str, n: int, denied: bool) -> None:
        self.count += n
        self.denied += n if denied else 0
        self.ips.add(ip)

    def out(self) -> dict[str, int]:
        return {"count": self.count, "denied": self.denied, "addresses": len(self.ips)}


def _top(d: dict[Any, _Sum], n: int) -> list[tuple[Any, _Sum]]:
    return sorted(d.items(), key=lambda x: -x[1].count)[:n]


TOP = 25


def origins(
    store, range_: "str | tr.Window", feeds: Feeds | None, domain: str = "", node: str = ""
) -> dict[str, Any]:
    """Arten, Dienste, Firmen und Adressen im Zeitraum, wahlweise für einen Host oder Node."""
    w = tr.window(range_)
    sel = Sel()
    if domain:
        sel.add("host", "eq", domain)
    if node:
        sel.add("node", "eq", node)
    c = Classifier(feeds)

    categories: dict[str, _Sum] = defaultdict(_Sum)
    services: dict[tuple[str, str], _Sum] = defaultdict(_Sum)
    # je Dienst: Firma und ob alle Anfragen bestätigt sind
    service_info: dict[tuple[str, str], tuple[str, bool | None]] = {}
    companies: dict[str, _Sum] = defaultdict(_Sum)
    company_categories: dict[str, Counter[str]] = defaultdict(Counter)
    flags: dict[str, _Sum] = defaultdict(_Sum)
    addresses: dict[str, _Sum] = defaultdict(_Sum)
    kinds: dict[str, Counter[Origin]] = defaultdict(Counter)
    info: dict[str, tuple[str, str]] = {}
    has_asn = False

    by = ["ip", "user_agent", "asn", "as_org", "country", "reason"]
    for (ip, ua, asn, as_org, country, reason), _, n in store.count(sel, w.start, w.end, by):
        n = int(n)
        num = int(float(asn)) if asn else None
        has_asn = has_asn or bool(num)
        o = c.classify(ip, ua, num, as_org)
        denied = reason in DENIED
        categories[o.category].add(ip, n, denied)
        if o.category not in ("browser", "datacenter"):
            key = (o.category, o.name)
            services[key].add(ip, n, denied)
            # Bei Apps und Fälschungen ist `company` nur der Netzbetreiber – gehört nicht zum Dienst
            known = o.company if o.company != as_org or o.verified else ""
            company, verified = service_info.get(key, (known, o.verified))
            service_info[key] = (company or known, verified if verified == o.verified else None)
        if o.company:
            companies[o.company].add(ip, n, denied)
            company_categories[o.company][o.category] += n
        for f in c.flags(ip):
            flags[f].add(ip, n, denied)
        addresses[ip].add(ip, n, denied)
        kinds[ip][o] += n
        if ip not in info or as_org:
            info[ip] = (country, as_org)

    main = {ip: k.most_common(1)[0][0] for ip, k in kinds.items()}
    # je Art die stärksten Adressen, damit die Auswahl einer Art in der Oberfläche vollständig ist
    per_category: Counter[str] = Counter()
    top_ips = []
    for ip, s in _top(addresses, len(addresses)):
        o = main[ip]
        marked = c.flags(ip)
        if per_category[o.category] >= TOP and not (marked and per_category["!"] < TOP):
            continue
        per_category[o.category] += 1
        per_category["!"] += bool(marked)
        top_ips.append(
            {
                "ip": ip,
                "country": info[ip][0] or None,
                "as_org": info[ip][1] or None,
                "category": o.category,
                "name": o.name,
                "company": o.company or None,
                "verified": o.verified,
                "flags": marked,
                "count": s.count,
                "denied": s.denied,
            }
        )
    return {
        **w.info(),
        "since": w.start,
        "total": sum(s.count for s in categories.values()),
        "categories": [{"key": k, **s.out()} for k, s in _top(categories, len(CATEGORIES))],
        "services": [
            {
                "category": k[0],
                "name": k[1],
                "company": service_info[k][0] or None,
                "verified": service_info[k][1],
                **s.out(),
            }
            for k, s in _top(services, 60)
        ],
        "companies": [
            {"name": k, "category": company_categories[k].most_common(1)[0][0], **s.out()}
            for k, s in _top(companies, TOP)
        ],
        "flags": [
            {"key": k, "label": BY_KEY[k].label, **s.out()} for k, s in _top(flags, len(flags))
        ],
        "addresses": top_ips,
        "labels": {k: BY_KEY[k].label for k in c.sets},
        "asn": has_asn,
    }
