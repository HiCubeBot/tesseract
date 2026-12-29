"""Datenschutz (#72): Fristen, gekürzte Adressen, Auskunft und Löschen je Person."""

import csv
import io
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError

from tesseract import audit, privacy, rollup
from tesseract.caddy.config import NodeSpec, _log_retention
from tesseract.db.models import (
    AuditEntry,
    Ban,
    Device,
    HostVersion,
    Location,
    LocationAlert,
    LogEntry,
    Node,
    Person,
    Setting,
    VisitorIp,
    utcnow,
)
from tesseract.services import caddy_at_least, get_general, set_general
from tests.test_hosts import HOST


def _db(c: TestClient):
    return c.app.state.db.sessionmaker()


def _log(db, days: float, ip: str = "203.0.113.57", uri: str = "/", **kw) -> LogEntry:
    node = db.scalar(select(Node).where(Node.kind == "local"))
    e = LogEntry(
        ts=utcnow() - timedelta(days=days), node_id=node.id, host="a.org", ip=ip, uri=uri, **kw
    )
    db.add(e)
    return e


def _clear_audit(db) -> None:
    """Einträge vom Einrichten des Tests entfernen – sie wären neuer als die nachgestellten."""
    with audit._unlocked(db):
        db.execute(text("DELETE FROM audit_log"))


def _old_audit(db, days: int, n: int = 1) -> None:
    for i in range(n):
        db.add(
            AuditEntry(
                created_at=utcnow() - timedelta(days=days), actor="admin", action="x", target=str(i)
            )
        )
    db.commit()


# ---------- Bausteine ----------


@pytest.mark.parametrize(
    ("ip", "short"),
    [
        ("203.0.113.57", "203.0.113.0"),
        ("2001:db8:1:2::3", "2001:db8:1::"),
        ("::ffff:198.51.100.9", "198.51.100.0"),
        ("203.0.113.0", "203.0.113.0"),
        ("kaputt", "kaputt"),
        (None, None),
    ],
)
def test_shorten(ip, short) -> None:
    assert privacy.shorten(ip) == short


def test_clean_uri() -> None:
    uri = "/login?mail=a@b.de&token=abc=1&flag&leer="
    assert privacy.clean_uri(uri, "keep") == uri
    assert privacy.clean_uri(uri, "remove") == "/login"
    masked = privacy.clean_uri(uri, "mask")
    assert masked == "/login?mail=***&token=***&***&leer=***"
    assert privacy.clean_uri(masked, "mask") == masked
    assert privacy.clean_uri("/ohne", "mask") == "/ohne"


def _spec(**kw) -> NodeSpec:
    return NodeSpec(admin_listen="", **kw)


def test_logfile_retention() -> None:
    assert _log_retention(_spec()) == {}
    assert _log_retention(_spec(log_keep_days=14)) == {"roll_size_mb": 10, "roll_keep_days": 14}
    daily = _log_retention(_spec(log_keep_days=14, log_roll_daily=True))
    # Zahl, kein Text: Caddy 2.11.0 liest time.Duration
    assert daily["roll_interval"] == 86_400 * 10**9 and daily["roll_keep"] > 14
    assert caddy_at_least("v2.11.0 h1:abc", (2, 11)) and caddy_at_least("2.12", (2, 11))
    assert not caddy_at_least("v2.10.2", (2, 11)) and not caddy_at_least(None, (2, 11))


# ---------- Audit-Log ----------


def test_audit_retention_keeps_chain(auth_client: TestClient) -> None:
    with _db(auth_client) as db:
        _clear_audit(db)
        _old_audit(db, 400, 3)
        _old_audit(db, 10, 2)
        assert audit.count_expired(db, utcnow() - timedelta(days=180)) == 3
        assert audit.prune(db, utcnow() - timedelta(days=180)) == 3
        state = audit.verify(db)
        assert state["ok"] and state["checked"] == 2 and state["removed"] == 3
        # Sperre gegen Ändern und Löschen gilt danach wieder
        for sql in ("DELETE FROM audit_log", "UPDATE audit_log SET actor = 'x'"):
            with pytest.raises(DatabaseError, match="unveränderlich"):
                db.execute(text(sql))
            db.rollback()
        # neue Einträge hängen an, der neueste bleibt auch bei abgelaufener Frist
        _old_audit(db, 5)
        audit.seal(db)
        assert audit.verify(db)["checked"] == 3
        assert audit.prune(db, utcnow()) == 2
        state = audit.verify(db)
        assert state["ok"] and state["checked"] == 1 and state["removed"] == 5


def test_audit_rewrite_refuses_broken_chain(auth_client: TestClient) -> None:
    with _db(auth_client) as db:
        _old_audit(db, 3, 3)
        audit.seal(db)
        sql = db.scalar(text("SELECT sql FROM sqlite_master WHERE name = 'audit_log_no_update'"))
        db.execute(text("DROP TRIGGER audit_log_no_update"))
        db.execute(text("UPDATE audit_log SET actor = 'jemand' WHERE target = '1'"))
        db.execute(text(sql))
        db.commit()
        with pytest.raises(audit.ChainBroken):
            audit.rewrite(db, lambda e: {"actor": "neu"})
        assert audit.verify(db)["ok"] is False


def test_audit_rewrite_rolls_back(auth_client: TestClient) -> None:
    with _db(auth_client) as db:
        _old_audit(db, 3, 3)

        def fail(e):
            if e.target == "2":
                raise RuntimeError
            return {"actor": "neu"}

        with pytest.raises(RuntimeError):
            audit.rewrite(db, fail)
        assert audit.verify(db)["ok"]
        assert db.scalar(select(func.count()).where(AuditEntry.actor == "neu")) == 0
        with pytest.raises(DatabaseError):
            db.execute(text("DELETE FROM audit_log"))
        db.rollback()


# ---------- Vorschau und Anwenden ----------


def _seed(c: TestClient) -> None:
    with _db(c) as db:
        _log(db, 20)
        _log(db, 10, uri="/a?mail=x@y.de")
        _log(db, 1, uri="/b?token=geheim")
        db.add(VisitorIp(ip="198.51.100.7", first_day="2020-01-01", last_day="2020-01-01"))
        db.add(
            VisitorIp(
                ip="198.51.100.8", first_day="2020-01-01", last_day=utcnow().date().isoformat()
            )
        )
        db.add(Ban(ip="203.0.113.57", created_at=utcnow() - timedelta(days=30)))
        db.add(
            Ban(
                ip="203.0.113.58",
                created_at=utcnow() - timedelta(days=30),
                lifted_at=utcnow() - timedelta(days=29),
            )
        )
        db.commit()
        _clear_audit(db)
        _old_audit(db, 300, 2)
        _old_audit(db, 1)


def test_update_changes_nothing(auth_client: TestClient) -> None:
    """Ohne eigene Entscheidung bleibt alles, wie es war."""
    _seed(auth_client)
    with _db(auth_client) as db:
        privacy.enforce(db, get_general(db))
        assert db.scalar(select(func.count()).select_from(LogEntry)) == 3
        assert set(db.scalars(select(LogEntry.ip))) == {"203.0.113.57"}
        assert audit.verify(db)["removed"] == 0


def test_recommended_with_preview(auth_client: TestClient) -> None:
    _seed(auth_client)
    state = auth_client.get("/api/privacy").json()
    want = state["recommended"]
    # 14 Tage sind schon Standard, ohne externen Speicher fehlt dessen Punkt
    assert "logs_days" not in want and "external_short_ip" not in want
    assert want["visitors"] == "hmac" and want["locations"] is False
    plan = {p["key"]: p for p in auth_client.post("/api/privacy/preview", json=want).json()}
    assert plan["ip_days"]["count"] == 2 and plan["query"]["count"] == 2
    assert plan["visitors"]["count"] == 2 and plan["audit_days"]["count"] == 2
    assert plan["audit_days"]["effect"] == "delete"
    # Vorschau ändert nichts, Anwenden braucht die Bestätigung
    assert auth_client.post("/api/privacy/apply", json=want).status_code == 409
    assert auth_client.get("/api/privacy").json()["recommended"] == want

    r = auth_client.post("/api/privacy/apply", json={**want, "confirm": True})
    assert r.status_code == 200, r.text
    assert r.json()["recommended"] == {}
    with _db(auth_client) as db:
        ips = dict(db.execute(select(LogEntry.uri, LogEntry.ip)).all())
        assert ips == {
            "/": "203.0.113.0",
            "/a?mail=***": "203.0.113.0",
            # jünger als 7 Tage: Auto-Sperre und WAF brauchen die volle Adresse
            "/b?token=***": "203.0.113.57",
        }
        assert set(db.scalars(select(Ban.ip))) == {"203.0.113.57", "203.0.113.0"}
        assert all(v.startswith("h:") for v in db.scalars(select(VisitorIp.ip)))
        assert "198.51.100" not in json.dumps([s.value for s in db.scalars(select(Setting))])
        assert privacy.visitor_total(db) >= 2
        assert audit.verify(db)["ok"] and audit.verify(db)["removed"] == 2
    entry = auth_client.get("/api/audit?q=privacy_changed").json()[0]
    assert entry["details"]["ip_days"] == [0, 7, 2]
    assert auth_client.get("/api/audit/verify").json()["ok"]


def test_logs_days_deletes(auth_client: TestClient) -> None:
    _seed(auth_client)
    r = auth_client.post("/api/privacy/apply", json={"logs_days": 7, "confirm": True})
    assert [(p["key"], p["count"]) for p in r.json()["applied"]] == [("logs_days", 2)]
    with _db(auth_client) as db:
        assert db.scalar(select(func.count()).select_from(LogEntry)) == 1
        # Tageswerte wurden vorher gesichert
        assert privacy._setting(db, rollup.STATE_KEY)["until"]


def test_limits(auth_client: TestClient) -> None:
    post = auth_client.post
    assert post("/api/privacy/apply", json={"audit_days": 5}).status_code == 422
    assert post("/api/privacy/apply", json={"query": "quatsch"}).status_code == 422
    auth_client.app.state.settings.logs_days = 30
    r = post("/api/privacy/apply", json={"logs_days": 7})
    assert r.status_code == 409 and ".env" in r.json()["detail"]
    assert auth_client.get("/api/privacy").json()["locked"] == ["logs_days"]


def test_logfile_days_reach_caddy(auth_client: TestClient, caddy, settings) -> None:
    settings.caddy_access_log = "/logs/access.log"
    auth_client.app.state.settings.caddy_access_log = "/logs/access.log"
    auth_client.post("/api/hosts", json=HOST)
    writer = caddy.last["logging"]["logs"]["tesseract_access"]["writer"]
    assert "roll_keep_days" not in writer and writer["roll_size_mb"] == 50
    assert auth_client.post("/api/privacy/apply", json={"logfile_days": 14}).status_code == 200
    writer = caddy.last["logging"]["logs"]["tesseract_access"]["writer"]
    assert writer["roll_keep_days"] == 14 and writer["roll_size_mb"] == 10
    assert auth_client.get("/api/privacy").json()["logfile_by_size"] == ["local"]


# ---------- Laufender Betrieb ----------


def test_ingest(auth_client: TestClient) -> None:
    now = utcnow()
    with _db(auth_client) as db:
        set_general(db, {"privacy_query": "mask", "privacy_ip_days": 7})
        p = privacy.Policy(get_general(db))
        assert p.entry("/x?a=1", "203.0.113.9", now) == ("/x?a=***", "203.0.113.9", "203.0.113.9")
        # von einem Agent spät nachgeliefert
        assert p.entry("/", "203.0.113.9", now - timedelta(days=8))[1] == "203.0.113.0"
        set_general(db, {"privacy_external_short_ip": True})
        p = privacy.Policy(get_general(db))
        assert p.entry("/", "203.0.113.9", now)[1:] == ("203.0.113.9", "203.0.113.0")


def test_collector_masks_and_sends_short_ip(auth_client: TestClient) -> None:
    collector = auth_client.app.state.logs
    collector.loki.enabled = True
    line = json.dumps(
        {
            "msg": "handled request",
            "ts": utcnow().timestamp(),
            "status": 200,
            "request": {
                "client_ip": "203.0.113.9",
                "host": "a.org",
                "method": "GET",
                "uri": "/s?q=geheim",
            },
        }
    )
    with _db(auth_client) as db:
        set_general(db, {"privacy_query": "mask", "privacy_external_short_ip": True})
        collector.local(db, [line], [])
        db.commit()
        e = db.scalar(select(LogEntry))
        assert e.uri == "/s?q=***" and e.ip == "203.0.113.9"
    (sent,) = collector.loki.queue
    assert sent["ip"] == "203.0.113.0" and sent["uri"] == "/s?q=***"


def test_ips_shortened_step_by_step(auth_client: TestClient) -> None:
    with _db(auth_client) as db:
        set_general(db, {"privacy_ip_days": 7})
        _log(db, 5)
        db.commit()
        g = get_general(db)
        rollup.run(db)
        privacy.enforce(db, g)
        assert db.scalar(select(LogEntry.ip)) == "203.0.113.57"
        later = utcnow() + timedelta(days=4)
        rollup.run(db, later)
        privacy.enforce(db, g, later)
        db.expire_all()
        assert db.scalar(select(LogEntry.ip)) == "203.0.113.0"


def test_visitor_key_changes_monthly(auth_client: TestClient) -> None:
    with _db(auth_client) as db:
        set_general(db, {"privacy_visitors": "hmac"})
        ids = privacy.visitor_ids(db, {"203.0.113.9"})
        assert ids == privacy.visitor_ids(db, {"203.0.113.9"})
        (vid,) = ids
        db.add(VisitorIp(ip=vid, first_day="2026-01-01", last_day="2026-01-01"))
        db.commit()
        key = privacy._setting(db, privacy.VISITORS)["key"]
        privacy.enforce(db, get_general(db), utcnow() + timedelta(days=32))
        # nur die Anzahl bleibt, der alte Schlüssel ist weg
        assert db.scalar(select(func.count()).select_from(VisitorIp)) == 0
        assert privacy.visitor_total(db) == 1
        assert privacy._setting(db, privacy.VISITORS)["key"] != key


# ---------- Checkliste ----------


def test_checklist(auth_client: TestClient) -> None:
    state = auth_client.get("/api/privacy").json()
    checks = {c["key"]: c["state"] for c in state["checks"]}
    assert checks["logs_days"] == "ok" and checks["ip_days"] == "open"
    assert checks["backup"] == "check" and "external_days" not in checks
    assert state["third_parties"] == []

    auth_client.put("/api/settings/general", json={"cloudflare_token": "geheim"})
    auth_client.put(
        "/api/settings/observability",
        json={"loki_url": "http://victorialogs:9428", "loki_kind": "victorialogs"},
    )
    state = auth_client.get("/api/privacy").json()
    checks = {c["key"]: c for c in state["checks"]}
    assert checks["external_days"] == {
        "key": "external_days",
        "state": "check",
        "value": "victorialogs",
    }
    assert "external_short_ip" in state["recommended"]
    parties = {p["key"]: p["target"] for p in state["third_parties"]}
    assert parties == {"cloudflare": "api.cloudflare.com", "logstore": "victorialogs"}
    assert "geheim" not in json.dumps(state)


def test_confirm(auth_client: TestClient) -> None:
    put = auth_client.put
    r = put("/api/privacy/confirm/policy", json={"done": True, "note": "Stand Mai"}).json()
    assert r["confirmed"]["policy"]["note"] == "Stand Mai" and r["confirmed"]["policy"]["by"]
    assert put("/api/privacy/confirm/quatsch", json={"done": True}).status_code == 422
    # Standorte bewusst eingeschaltet: erfüllt und nicht mehr in den Empfehlungen
    r = put("/api/privacy/confirm/locations", json={"done": True}).json()
    assert "locations" not in r["recommended"]
    r = put("/api/privacy/confirm/locations", json={"done": False}).json()
    assert "locations" in r["recommended"]


def test_restic_host() -> None:
    f = privacy._restic_host
    assert f("rest:https://nutzer:pass@backup.example.org/repo") == "backup.example.org"
    assert f("sftp:nutzer@nas:/pfad") == "nas"
    assert f("/mnt/backup") == ""


# ---------- Personen ----------


def _person(c: TestClient) -> int:
    c.post("/api/ca/setup", json={"passphrase": "root-passphrase-123"})
    pid = c.post("/api/persons", json={"name": "Anna", "note": "", "group_ids": []}).json()["id"]
    c.post("/api/persons", json={"name": "Annabell", "note": "", "group_ids": []})
    r = c.post(f"/api/persons/{pid}/devices", json={"name": "Annas iPhone", "platform": "ios"})
    assert r.status_code == 201, r.text
    host = {**HOST, "access": "mtls", "grant_person_ids": [pid]}
    assert c.post("/api/hosts", json=host).status_code == 201
    with _db(c) as db:
        dev = db.scalar(select(Device).where(Device.person_id == pid))
        _log(db, 1, uri="=cmd()", device_id=dev.id)
        _log(db, 1, uri="/fremd")
        now = utcnow()
        db.add(
            LocationAlert(
                person_id=pid,
                created_at=now - timedelta(days=9),
                kind="country",
                ip="203.0.113.57",
                details={"to": {"ip": "203.0.113.57", "country": "FR"}, "km": 5},
            )
        )
        db.add(
            Location(
                person_id=pid,
                device_id=dev.id,
                hour=now,
                ip="203.0.113.57",
                first_seen=now,
                last_seen=now,
            )
        )
        audit.record(
            db,
            actor="Anna (Annas iPhone)",
            action="host_updated",
            target="wiki.example.org",
            details={"hinweis": "Anna war das"},
            ip="203.0.113.57",
        )
        db.commit()
    return pid


def test_export(auth_client: TestClient) -> None:
    pid = _person(auth_client)
    r = auth_client.get(f"/api/privacy/persons/{pid}/export.json")
    assert "auskunft-Anna.json" in r.headers["content-disposition"]
    data = r.json()
    assert data["person"]["name"] == "Anna" and data["devices"][0]["name"] == "Annas iPhone"
    assert [x["uri"] for x in data["requests"]] == ["=cmd()"] and len(data["locations"]) == 1
    assert data["hosts"] == [HOST["domain"].lower()]
    # ganze Wörter: Einträge zu „Annabell“ gehören nicht dazu
    assert data["audit"] and "Annabell" not in json.dumps(data["audit"])
    for secret in ("p12", "cert_pem", "fingerprint", "token", "secret", "code_enc"):
        assert secret not in r.text
    text_ = auth_client.get(f"/api/privacy/persons/{pid}/export.csv").content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text_), delimiter=";"))
    assert ["person", "1", "name", "Anna"] in rows
    # nie als Formel öffnen
    assert ["requests", "1", "uri", "'=cmd()"] in rows
    assert auth_client.get("/api/audit?q=person_exported").json()[0]["target"] == "Anna"
    assert auth_client.get("/api/privacy/persons/999/export.json").status_code == 404


def test_location_alerts_are_shortened(auth_client: TestClient) -> None:
    _person(auth_client)
    with _db(auth_client) as db:
        privacy.enforce(db, {**get_general(db), "privacy_ip_days": 7})
        a = db.scalar(select(LocationAlert))
        assert a.ip == a.details["to"]["ip"] == "203.0.113.0"
        assert a.details["to"]["country"] == "FR" and a.details["km"] == 5
        # frischer Standort: noch voll, für die Erkennung gebraucht
        assert db.scalar(select(Location.ip)) == "203.0.113.57"


def test_erase(auth_client: TestClient) -> None:
    pid = _person(auth_client)
    p = auth_client.get(f"/api/privacy/persons/{pid}/erase").json()
    assert p["devices"] == 1 and p["requests"] == 1 and p["audit"] >= 3
    r = auth_client.post(f"/api/privacy/persons/{pid}/erase")
    assert r.status_code == 200, r.text
    alias = r.json()["alias"]
    assert alias.startswith("Person-") and r.json()["requests"] == 1
    with _db(auth_client) as db:
        assert db.get(Person, pid) is None
        assert db.scalars(select(LogEntry.uri)).all() == ["/fremd"]
        entries = [
            json.dumps([e.actor, e.target, e.details], ensure_ascii=False)
            for e in db.scalars(select(AuditEntry))
        ]
        assert not [e for e in entries if "Anna" in e.replace("Annabell", "")]
        assert any("Annabell" in e for e in entries) and any(alias in e for e in entries)
        e = db.scalar(select(AuditEntry).where(AuditEntry.action == "host_updated"))
        assert e.actor == f"{alias} ({alias}-Gerät)" and e.ip is None
        versions = json.dumps([v.snapshot for v in db.scalars(select(HostVersion))])
        assert alias in versions and '"Anna"' not in versions
    state = auth_client.get("/api/audit/verify").json()
    assert state["ok"] is True
    last = auth_client.get("/api/audit?q=person_erased").json()[0]
    assert last["target"] == alias and last["details"]["old_hash"] != last["details"]["new_hash"]


def test_erase_keeps_admin_actions(auth_client: TestClient) -> None:
    """Heißt die Person wie ein Admin-Konto, bleiben dessen Einträge unverändert."""
    pid = auth_client.post("/api/persons", json={"name": "admin", "note": "", "group_ids": []})
    assert pid.status_code == 201, pid.text
    auth_client.post(f"/api/privacy/persons/{pid.json()['id']}/erase")
    entry = auth_client.get("/api/audit?q=person_created").json()[0]
    assert entry["actor"] == "admin" and entry["target"].startswith("Person-") and entry["ip"]


def test_only_admins(client: TestClient) -> None:
    for path in ("/api/privacy", "/api/privacy/persons/1/export.json"):
        assert client.get(path).status_code == 401
