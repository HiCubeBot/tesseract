"""Eigener Zeitraum in der Statistik (#51): from/to, feinere Schritte, alle drei Log-Speicher."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from tesseract import hoststats, stats, stats_external
from tesseract import timerange as tr
from tesseract.db.models import utcnow
from tesseract.logstore import LokiStore, Sel, VictoriaLogsStore
from tests.test_stats import _add

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_window_and_step() -> None:
    w = tr.window("7d", now=NOW)
    assert w.key == "7d" and w.span == timedelta(days=7) and w.step == tr.HOUR
    assert tr.window("quatsch", now=NOW).key == "24h"
    c = tr.window("24h", NOW - timedelta(hours=2), NOW - timedelta(hours=1), now=NOW)
    assert c.custom and c.step == tr.MINUTE and c.prev == NOW - timedelta(hours=3)
    assert tr.window("24h", NOW - timedelta(hours=6), NOW, now=NOW).step == tr.FIVE
    assert tr.window("24h", NOW - timedelta(hours=10), NOW, now=NOW).step == tr.HOUR
    # Ende in der Zukunft wird auf jetzt gekürzt; ohne Zeitzone = UTC
    c = tr.window("24h", datetime(2026, 12, 10, 10, 0), NOW + timedelta(hours=5), now=NOW)
    assert c.end == NOW and c.start.tzinfo is UTC
    for frm, to in (
        (NOW - timedelta(minutes=2), NOW),
        (NOW - timedelta(days=100), NOW),
        (NOW, None),
    ):
        with pytest.raises(HTTPException):
            tr.window("24h", frm, to, now=NOW)
    assert tr.window(c) is c
    assert c.info()["step"] == 3600 or c.info()["range"] == "custom"


def test_bucket_key() -> None:
    t = datetime(2026, 12, 10, 19, 37, 12, tzinfo=UTC)
    assert tr.bucket_key(t) == "2026-12-10T19:00:00Z"
    assert tr.bucket_key(t, tr.FIVE) == "2026-12-10T19:35:00Z"
    assert tr.bucket_key(t, tr.MINUTE) == "2026-12-10T19:37:00Z"


def _rows():
    # jetzt − 5, − 20, − 50 Minuten; dazu eine Anfrage vor 3 Stunden
    return [
        {"ago": 5},
        {"ago": 20, "status": 502},
        {"ago": 50, "reason": "waf", "status": 403, "ip": "198.51.100.9"},
        {"ago": 180},
    ]


def test_sqlite_custom_window(auth_client: TestClient) -> None:
    _add(auth_client, _rows())
    now = utcnow()
    frm, to = now - timedelta(minutes=60), now
    with auth_client.app.state.db.sessionmaker() as db:
        w = tr.window("24h", frm, to)
        t = stats.traffic(db, w, None)
        # die Anfrage vor 3 Stunden liegt außerhalb
        assert t["total"] == 3
        keys = [h["t"] for h in t["hourly"]]
        # Minuten-Buckets (Ausschnitt ≤ 2 h)
        assert all(k.endswith(":00Z") for k in keys) and len(set(keys)) == 3
        assert {k[14:16] for k in keys} != {"00"}
        sec = stats.security(db, w, None)
        assert sec["denied"] == 1
    # API: from/to, Zeitraum in der Antwort
    params = {"from": frm.isoformat(), "to": to.isoformat()}
    r = auth_client.get("/api/stats/traffic", params=params)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["range"] == "custom" and d["step"] == 60 and d["total"] == 3
    for path in ("/api/stats/security", "/api/stats/bots", "/api/stats/geo"):
        r = auth_client.get(path, params=params)
        assert r.status_code == 200 and r.json()["range"] == "custom", path
    host = auth_client.get("/api/stats/host", params={"domain": "git.example.org", **params})
    h = host.json()
    assert h["requests"]["total"] == 3 and h["step"] == 60
    assert len(h["hourly"]) in (60, 61)
    # Vorzeitraum gleich lang, direkt davor: die Anfrage vor 3 h liegt nicht darin
    assert h["requests"]["previous"] == 0
    wide = {"from": (now - timedelta(hours=4)).isoformat(), "to": to.isoformat()}
    h = auth_client.get("/api/stats/host", params={"domain": "git.example.org", **wide}).json()
    assert h["step"] == 300 and h["requests"]["total"] == 4
    # Logs aus genau diesem Fenster
    logs = auth_client.get(
        "/api/logs",
        params={
            "from": (now - timedelta(minutes=30)).isoformat(),
            "to": (now - timedelta(minutes=10)).isoformat(),
        },
    ).json()
    assert [e["status"] for e in logs["entries"]] == [502]
    # Fehler
    bad = auth_client.get("/api/stats/traffic", params={"from": now.isoformat()})
    assert bad.status_code == 422
    # „Gesamt“ bleibt ohne from/to
    assert auth_client.get("/api/stats/traffic", params={"range": "all"}).json()["range"] == "all"


def test_hoststats_sqlstore_previous(auth_client: TestClient) -> None:
    from tesseract.sqlstore import SqlStore

    _add(auth_client, [{"ago": 10}, {"ago": 70}, {"ago": 75}])
    now = utcnow()
    with auth_client.app.state.db.sessionmaker() as db:
        w = tr.window("24h", now - timedelta(minutes=60), now)
        d = hoststats.host(SqlStore(db), "git.example.org", w)
    assert d["requests"] == {"total": 1, "previous": 2}
    assert sum(h["previous"] for h in d["hourly"]) == 2


def test_loki_custom_step() -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.params)
        return httpx.Response(200, json={"status": "success", "data": {"result": []}})

    s = LokiStore("http://loki:3100", "", httpx.MockTransport(handler))
    w = tr.window("24h", NOW - timedelta(hours=3, minutes=7), NOW, now=NOW)
    stats_external.traffic(s, w, None)
    p = calls[0]
    assert p["step"] == "300s" and "[300s]" in p["query"]
    # an 5 Minuten ausgerichtet: Beginn 08:50 → erster Wert 08:55
    start = datetime.fromtimestamp(int(p["start"]) / 1e9, UTC)
    assert start == datetime(2026, 12, 10, 8, 55, tzinfo=UTC)


def test_victorialogs_custom_step() -> None:
    queries = []

    def handler(request: httpx.Request) -> httpx.Response:
        q = dict(httpx.QueryParams(request.content.decode()))["query"]
        queries.append(q)
        if "_time:60s" in q:
            return httpx.Response(
                200, text='{"_time":"2026-12-10T11:42:00Z","reason":"waf","status":"403","v":"2"}\n'
            )
        return httpx.Response(200, text="")

    s = VictoriaLogsStore("http://vl:9428", "", httpx.MockTransport(handler))
    w = tr.window("24h", NOW - timedelta(minutes=30), NOW, now=NOW)
    out = stats_external.security(s, w, None)
    assert out["hourly"] == [{"t": "2026-12-10T11:42:00Z", "waf": 2}]
    assert any("_time:60s" in q for q in queries)
    assert any("_time:[2026-12-10T11:30:00.000000Z" in q for q in queries)
    rows = s.count(Sel(), w.start, w.end, [], tr.MINUTE)
    assert rows[0][1] == datetime(2026, 12, 10, 11, 42, tzinfo=UTC)
