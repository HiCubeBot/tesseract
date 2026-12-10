"""Statistik zu Personen (#53): je Person, Übersicht unter Nutzung, alle drei Log-Speicher."""

from datetime import timedelta

import httpx
from fastapi.testclient import TestClient

from tesseract import audit, personstats
from tesseract import timerange as tr
from tesseract.db.models import Device, Person, utcnow
from tesseract.logstore import LokiStore, VictoriaLogsStore
from tests.test_stats import _add

IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)


def _person(c: TestClient, name: str = "Anna") -> tuple[int, int]:
    c.post("/api/ca/setup", json={"passphrase": "root-passphrase-123"})
    p = c.post("/api/persons", json={"name": name}).json()
    r = c.post(f"/api/persons/{p['id']}/devices", json={"name": "iPhone"})
    assert r.status_code == 201, r.text
    return p["id"], r.json()["device"]["id"]


def test_os_of() -> None:
    assert personstats.os_of(IPHONE) == "iOS"
    assert personstats.os_of("Mozilla/5.0 (Windows NT 10.0; Win64; x64)") == "Windows"
    assert personstats.os_of("curl/8") is None


def test_person_stats_sqlite(auth_client: TestClient) -> None:
    pid, did = _person(auth_client)
    _add(
        auth_client,
        [
            {"ago": 5, "device_id": did, "user_agent": IPHONE, "size": 1000},
            {"ago": 30, "device_id": did, "user_agent": IPHONE, "host": "fotos.example.org"},
            {"ago": 40, "device_id": did, "user_agent": IPHONE, "status": 403, "reason": "waf"},
            # Vortag (Vorzeitraum) und eine fremde Anfrage ohne Gerät
            {"ago": 60 * 25, "device_id": did, "user_agent": IPHONE},
            {"ago": 5},
        ],
    )
    with auth_client.app.state.db.sessionmaker() as db:
        audit.record(
            db,
            actor="Anna",
            action="host_login",
            target="wiki.example.org",
            details={"method": "password+totp"},
            ip="192.0.2.5",
        )
        audit.record(
            db,
            actor="Anna",
            action="host_login_failed",
            target="wiki.example.org",
            details={"method": "totp"},
            ip="192.0.2.5",
        )
        db.commit()

    r = auth_client.get("/api/stats/person", params={"person_id": pid, "range": "24h"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"] == "sqlite" and d["person"]["name"] == "Anna"
    assert d["requests"] == {"total": 3, "previous": 1}
    assert d["denied"] == {"total": 1, "reasons": {"waf": 1}}
    assert [h["host"] for h in d["hosts"]] == ["git.example.org", "fotos.example.org"]
    assert d["hosts"][0]["share"] == 66.7 and d["hosts"][0]["last"]
    dev = d["devices"][0]
    assert dev["name"] == "iPhone" and dev["os"] == "iOS" and dev["client"] == "Safari"
    assert dev["requests"] == 3 and dev["bytes"] >= 1000
    assert d["logins"]["success"] == 1 and d["logins"]["failed"] == 1
    assert d["logins"]["methods"] == {"password": 1, "totp": 1}
    assert sum(h["n"] for h in d["heat"]) == 3
    assert sum(h["requests"] for h in d["hourly"]) == 3

    # eigener Ausschnitt (#51) geht auch
    now = utcnow()
    r = auth_client.get(
        "/api/stats/person",
        params={
            "person_id": pid,
            "from": (now - timedelta(minutes=20)).isoformat(),
            "to": now.isoformat(),
        },
    )
    assert r.json()["requests"]["total"] == 1
    assert auth_client.get("/api/stats/person", params={"person_id": 999}).status_code == 404
    # Admin ist keine Person mit Zertifikat
    assert auth_client.get("/api/stats/me").status_code == 409


def test_people_overview(auth_client: TestClient) -> None:
    pid, did = _person(auth_client)
    bid, bdid = _person(auth_client, "Ben")
    _add(auth_client, [{"ago": 5, "device_id": did, "size": 5000}, {"ago": 6, "device_id": did}])
    with auth_client.app.state.db.sessionmaker() as db:
        # Ben: Gerät seit 60 Tagen ungenutzt, läuft in 10 Tagen ab
        dev = db.get(Device, bdid)
        dev.created_at = utcnow() - timedelta(days=90)
        dev.last_seen_at = utcnow() - timedelta(days=60)
        dev.not_after = utcnow() + timedelta(days=10)
        db.get(Person, bid).created_at = utcnow() - timedelta(days=90)
        # Carla: nur Host-Anmeldung
        db.add(Person(name="Carla"))
        audit.record(
            db,
            actor="Carla",
            action="host_login",
            target="wiki.example.org",
            details={"method": "passkey"},
        )
        db.commit()

    r = auth_client.get("/api/stats/people", params={"range": "7d", "inactive_days": 30})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["active"] == 2  # Anna (Gerät) und Carla (Anmeldung)
    assert d["days"][-1]["active"] == 2
    assert d["ranking"][0] == {"id": pid, "person": "Anna", "requests": 2, "bytes": 5100}
    assert [x["name"] for x in d["idle_devices"]] == ["iPhone"]
    assert d["idle_devices"][0]["person"] == "Ben"
    assert [x["person"] for x in d["idle_persons"]] == ["Ben"]
    assert d["expiring"][0]["person"] == "Ben"
    assert {x["person"] for x in d["new_persons"]} == {"Anna", "Carla"}
    assert d["logins"]["success"] == 1 and d["logins"]["methods"] == {"passkey": 1}

    # Filter nach Gruppe: neue Gruppe nur mit Ben
    g = auth_client.post("/api/groups", json={"name": "Familie"}).json()
    auth_client.put(f"/api/persons/{bid}", json={"name": "Ben", "group_ids": [g["id"]]})
    d = auth_client.get("/api/stats/people", params={"group_id": g["id"]}).json()
    assert d["group"]["name"] == "Familie" and d["persons"] == 1
    assert d["ranking"] == [] and d["active"] == 0


def _empty_loki(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.params.get("query", ""))
        return httpx.Response(200, json={"status": "success", "data": {"result": []}})

    return handler


def test_person_stats_loki_and_victorialogs(auth_client: TestClient) -> None:
    _person(auth_client)
    calls: list[str] = []
    loki = LokiStore("http://loki:3100", "", httpx.MockTransport(_empty_loki(calls)))
    vl_queries: list[str] = []

    def vl_handler(request: httpx.Request) -> httpx.Response:
        vl_queries.append(dict(httpx.QueryParams(request.content.decode()))["query"])
        return httpx.Response(200, text="")

    vl = VictoriaLogsStore("http://vl:9428", "", httpx.MockTransport(vl_handler))
    with auth_client.app.state.db.sessionmaker() as db:
        p = db.query(Person).filter_by(name="Anna").one()
        for store in (loki, vl):
            d = personstats.person(store, db, p, tr.window("7d"))
            assert d["requests"]["total"] == 0 and d["devices"][0]["name"] == "iPhone"
            o = personstats.people(store, db, "7d")
            assert o["persons"] == 1
    assert calls and all('person="Anna"' in q for q in calls if "Anna" in q)
    assert any("Anna" in q for q in calls)
    assert any("Anna" in q for q in vl_queries)


def test_logs_search_person(auth_client: TestClient) -> None:
    from tesseract.logstore import sel_from_query

    _, did = _person(auth_client, "Anna Muster")
    _add(auth_client, [{"ago": 5, "device_id": did}, {"ago": 6}])
    r = auth_client.get("/api/logs", params={"q": 'person:"anna muster"'})
    assert r.status_code == 200, r.text
    body = r.json()
    items = body["entries"]
    assert len(items) == 1
    s = sel_from_query('person:"Anna Muster"')
    assert s.conds[0].field == "person" and s.conds[0].op == "ire"
