"""Einordnung der Anfragen (KI, Suche, Scanner …) und IP-Listen."""

import ipaddress

import httpx
import pytest
from fastapi.testclient import TestClient

from tesseract.ipfeeds import FEEDS, Feeds, NetSet, parse
from tesseract.origins import Classifier
from tests.test_stats import _add

CHROME = "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
META = "facebookexternalhit/1.1"
GPTBOT = "Mozilla/5.0 AppleWebKit/537.36 (compatible; GPTBot/1.2; +https://openai.com/gptbot)"


def _nets(*n: str) -> NetSet:
    return NetSet(ipaddress.ip_network(x) for x in n)


def test_parse_formats() -> None:
    google = '{"prefixes": [{"ipv4Prefix": "66.249.64.0/27"}, {"ipv6Prefix": "2001:4860::/32"}]}'
    assert [str(n) for n in parse(google)] == ["66.249.64.0/27", "2001:4860::/32"]
    drop = '{"cidr":"1.10.16.0/20","sblid":"SBL1"}\n{"type":"metadata","size":1}\n'
    assert [str(n) for n in parse(drop)] == ["1.10.16.0/20"]
    text = "# Kopf\n1.2.3.4\n5.6.0.0/16 ; Grund\nkaputt\n0.0.0.0/0\n"
    assert [str(n) for n in parse(text)] == ["1.2.3.4/32", "5.6.0.0/16"]
    assert parse("<html>Fehler</html>") == []


def test_netset() -> None:
    s = _nets("1.2.3.0/24", "1.2.4.0/24", "9.9.9.9/32", "2001:db8::/32")
    has = lambda ip: ipaddress.ip_address(ip) in s  # noqa: E731
    assert has("1.2.3.0") and has("1.2.4.255") and has("9.9.9.9") and has("2001:db8::1")
    assert not any(map(has, ("1.2.2.255", "1.2.5.0", "9.9.9.10", "0.0.0.1", "2001:db9::")))


def test_classify_without_lists() -> None:
    c = Classifier()
    o = c.classify("8.8.8.8", GPTBOT)
    assert (o.category, o.name, o.company, o.verified) == ("ai", "GPTBot", "OpenAI", None)
    assert c.classify("8.8.8.8", GOOGLEBOT).category == "search"
    assert c.classify("8.8.8.8", "Mozilla/5.0 zgrab/0.x").category == "scanner"
    assert c.classify("8.8.8.8", "Mozilla/5.0 (compatible; AhrefsBot/7.0)").category == "seo"
    assert c.classify("8.8.8.8", "curl/8.5").category == "app"
    assert c.classify("8.8.8.8", "").category == "bot"
    assert c.classify("8.8.8.8", "FooBot/1.0").category == "bot"
    home = c.classify("8.8.8.8", CHROME, 3320, "Deutsche Telekom AG")
    assert (home.category, home.company) == ("browser", "Deutsche Telekom AG")
    assert c.classify("8.8.8.8", CHROME, 24940, "Hetzner Online GmbH").category == "datacenter"
    # ohne Liste bestätigt das eigene Netz des Betreibers
    meta = c.classify("8.8.8.8", "facebookexternalhit/1.1", 32934, "Meta")
    assert meta.verified is True


def test_classify_with_lists() -> None:
    sets = {
        "google": _nets("66.249.64.0/19"),
        "datacenter": _nets("45.0.0.0/16"),
        "firehol": _nets("45.0.1.0/24", "10.0.0.0/8"),
    }
    c = Classifier(Feeds(sets))
    assert c.classify("66.249.66.1", GOOGLEBOT).verified is True
    fake = c.classify("45.0.1.9", GOOGLEBOT, 1, "Beispiel Hosting")
    assert (fake.category, fake.name, fake.verified) == ("fake", "Googlebot", False)
    # Browser-Kennung aus dem Netz eines Crawlers
    hidden = c.classify("66.249.66.1", CHROME)
    assert (hidden.category, hidden.company, hidden.verified) == ("search", "Google", True)
    assert c.classify("45.0.9.9", CHROME).category == "datacenter"
    assert c.flags("45.0.1.9") == ["firehol"]
    # FireHOL enthält auch private Netze – die eigenen Geräte sind nicht verdächtig
    assert c.flags("10.0.0.5") == []
    assert c.classify("10.0.0.5", GOOGLEBOT).verified is None


def test_origins_api(auth_client: TestClient) -> None:
    auth_client.app.state.ip_feeds = Feeds({"firehol": _nets("45.0.1.0/24")})
    _add(
        auth_client,
        [
            {"user_agent": GPTBOT, "ip": "20.0.0.1"},
            {"user_agent": GPTBOT, "ip": "20.0.0.2", "status": 403, "reason": "waf"},
            {"user_agent": CHROME, "ip": "45.0.1.1"},
            {"user_agent": META, "ip": "20.0.0.3", "asn": 32934, "as_org": "Meta"},
            {"user_agent": META, "ip": "20.0.0.4", "asn": 1, "as_org": "Andere"},
            {"user_agent": GOOGLEBOT, "ip": "66.249.66.1", "host": "andere.example.org"},
        ],
    )
    d = auth_client.get("/api/stats/origins").json()
    assert d["total"] == 6
    fb = next(s for s in d["services"] if s["category"] == "social")
    assert (fb["count"], fb["company"], fb["verified"]) == (2, "Meta", None)
    cats = {c["key"]: c for c in d["categories"]}
    assert cats["ai"] == {"key": "ai", "count": 2, "denied": 1, "addresses": 2}
    assert d["services"][0]["name"] == "GPTBot" and d["services"][0]["company"] == "OpenAI"
    assert d["companies"][0]["name"] == "OpenAI"
    assert d["flags"] == [
        {"key": "firehol", "label": "FireHOL Level 1", "count": 1, "denied": 0, "addresses": 1}
    ]
    # gleicher Dienst mit und ohne Bestätigung ist eine Zeile (sonst doppelte Namen in der Liste)
    keys = [(s["category"], s["name"]) for s in d["services"]]
    assert len(keys) == len(set(keys))
    marked = next(a for a in d["addresses"] if a["ip"] == "45.0.1.1")
    assert marked["flags"] == ["firehol"] and marked["category"] == "browser"
    one = auth_client.get("/api/stats/origins", params={"domain": "andere.example.org"}).json()
    assert [c["key"] for c in one["categories"]] == ["search"]


@pytest.fixture
def requests_seen(auth_client: TestClient) -> list[str]:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.host == "lists.blocklist.de":
            return httpx.Response(503)
        return httpx.Response(200, text="1.2.3.0/24\n")

    auth_client.app.state.ip_feeds_transport = httpx.MockTransport(handler)
    return seen


def test_feeds_api(auth_client: TestClient, requests_seen: list[str]) -> None:
    feeds = auth_client.get("/api/ip-feeds").json()
    assert len(feeds) == len(FEEDS) and not any(f["enabled"] for f in feeds)
    assert requests_seen == []  # ohne Auswahl keine Anfrage nach außen

    r = auth_client.put("/api/ip-feeds", json={"enabled": ["firehol", "blocklist_de"]})
    got = {f["key"]: f for f in r.json()}
    assert got["firehol"]["enabled"] and got["firehol"]["count"] == 1
    assert got["firehol"]["updated_at"] and got["firehol"]["error"] is None
    assert "503" in got["blocklist_de"]["error"] and got["blocklist_de"]["count"] is None
    assert auth_client.put("/api/ip-feeds", json={"enabled": ["x"]}).status_code == 422

    # frische Liste: aus der Ablage, nur die fehlende wird noch einmal versucht
    requests_seen.clear()
    app = auth_client.app
    app.state.ip_feeds = Feeds()
    settings = app.state.settings
    app.state.ip_feeds.refresh(settings, ["firehol"], app.state.ip_feeds_transport)
    assert requests_seen == [] and len(app.state.ip_feeds.sets["firehol"]) == 1
    # ausgeschaltet: aus dem Speicher
    app.state.ip_feeds.refresh(settings, [], app.state.ip_feeds_transport)
    assert app.state.ip_feeds.sets == {}
