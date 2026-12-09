"""Wartungsmodus pro Host (#48): Seite, Caddy-Route, Zeitplan, API, Monitor, Statusseite."""

import base64
import hashlib
import re
from datetime import timedelta

from fastapi.testclient import TestClient

from tesseract import maintenance as maint
from tesseract import monitor
from tesseract.caddy.config import HostSpec, MaintenanceSpec, NodeSpec, build_config
from tesseract.db.models import AuditEntry, Host, Incident, MonitorState, utcnow
from tesseract.notify import get_config
from tests.conftest import FakeCaddy
from tests.test_hosts import HOST

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode()


def _create(c: TestClient, domain: str = "musik.example.org") -> dict:
    r = c.post("/api/hosts", json={**HOST, "domain": domain})
    assert r.status_code == 201, r.text
    return r.json()["host"]


def _routes(caddy: FakeCaddy, domain: str) -> list[dict]:
    for r in caddy.last["apps"]["http"]["servers"]["https"]["routes"]:
        if r.get("match", [{}])[0].get("host") == [domain]:
            return r["handle"][0]["routes"]
    raise AssertionError(domain)


def _is_page(h: dict) -> bool:
    if h.get("handler") == "subroute":
        return any(_is_page(x) for r in h["routes"] for x in r["handle"])
    return h.get("handler") == "static_response" and h.get("status_code") == 503


def _maintenance_route(routes: list[dict]) -> dict | None:
    for r in routes:
        if any(_is_page(h) for h in r.get("handle", [])):
            return r
    return None


def _page(route: dict) -> dict:
    """static_response der Wartungsseite (bei zwei Sprachen: die deutsche)."""
    h = next(x for x in route["handle"] if x["handler"] != "log_append")
    if h["handler"] == "subroute":
        return h["routes"][0]["handle"][0]
    return h


# ---------- Seite ----------


def test_markdown_is_safe() -> None:
    out = maint.markdown(
        "# Titel\n\n**fett** und *kursiv* `x`\nZeile 2\n\n- a\n- b\n\n1. eins\n2. zwei\n\n"
        "<script>alert(1)</script> [ok](https://a.de) [böse](javascript:alert(1))"
    )
    assert "<h2>Titel</h2>" in out
    assert "<strong>fett</strong>" in out and "<em>kursiv</em>" in out and "<code>x</code>" in out
    assert "<br>Zeile 2" in out
    assert "<ul><li>a</li><li>b</li></ul>" in out and "<ol><li>eins</li><li>zwei</li></ol>" in out
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert '<a href="https://a.de" rel="noopener">ok</a>' in out
    assert "javascript:" not in out.split("böse")[0] and 'href="javascript' not in out


def test_render_placeholders_escaped_and_bilingual() -> None:
    page = {**maint.DEFAULT_PAGE, "text": "{{host}}: {{grund}} – bis {{ende}}, {{kontakt}}"}
    page["text_en"] = "{{host}} back at {{ende}}"
    end = utcnow().replace(microsecond=0) + timedelta(hours=2)
    ctx = maint.context("a.de", end, "<b>Update</b>", "it@a.de")
    de = maint.render(page, ctx, "de")
    assert "a.de: &lt;b&gt;Update&lt;/b&gt;" in de and "<b>Update" not in de
    assert end.strftime("%d.%m.%Y, %H:%M UTC") in de and "it@a.de" in de
    assert 'data-ende="' in de and "<script>" in de and 'http-equiv="refresh"' in de
    en = maint.render(page, ctx, "en")
    assert "a.de back at " + end.strftime("%Y-%m-%d %H:%M UTC") in en and 'lang="en"' in en
    assert maint.has_english(page)
    # ohne Ende kein Countdown, kein Skript
    assert "<script>" not in maint.render(page, maint.context("a.de"), "de")


def test_expert_mode_files_and_csp() -> None:
    page = {
        **maint.DEFAULT_PAGE,
        "mode": "html",
        "html": '<html><body><img src="{{datei:logo.png}}"><p>{{grund}}</p>'
        "<p>{{countdown}}</p><script>alert(1)</script></body></html>",
        "files": [{"name": "logo.png", "type": "image/png", "data": PNG}],
    }
    end = utcnow() + timedelta(hours=1)
    out = maint.render(page, maint.context("a.de", end, "<i>x</i>"))
    assert f'src="data:image/png;base64,{PNG}"' in out
    assert "&lt;i&gt;x&lt;/i&gt;" in out
    assert out.count(maint.COUNTDOWN_SCRIPT) == 1 and 'data-ende="' in out
    # nur das eigene Skript ist per Hash erlaubt – das eingefügte alert(1) nicht
    digest = base64.b64encode(hashlib.sha256(maint.COUNTDOWN_SCRIPT.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in maint.CSP
    assert "default-src 'none'" in maint.CSP and "img-src data:" in maint.CSP
    assert not maint.has_english(page)


def test_page_size_limit() -> None:
    big = base64.b64encode(b"x" * 800_000).decode()
    page = {**maint.DEFAULT_PAGE, "mode": "html", "html": "{{datei:a.bin}}"}
    page["files"] = [{"name": "a.bin", "type": "application/octet-stream", "data": big}]
    assert "zu groß" in maint.check_page(page)
    assert maint.check_page(maint.DEFAULT_PAGE) is None


# ---------- Caddy ----------


def test_caddy_route() -> None:
    m = MaintenanceSpec(
        body="<p>de</p>",
        body_en="<p>en</p>",
        retry_after="Wed, 09 Dec 2026 22:00:00 GMT",
        csp=maint.CSP,
        paths=("/admin",),
        exempt_paths=("/api/health",),
        exempt_ranges=("192.168.1.0/24",),
        exempt_fingerprints=("ab" * 32,),
    )
    host = HostSpec(
        id=1,
        domain="a.example.org",
        upstream_scheme="http",
        upstream_host="10.0.0.1",
        upstream_port=80,
        internal=True,
        robots="User-agent: *\n",
        maintenance=m,
    )
    cfg = build_config(
        NodeSpec(admin_listen="localhost:2019", hosts=[host], client_ca_der_b64="Q0E=")
    )
    route = cfg["apps"]["http"]["servers"]["https"]["routes"][0]["handle"][0]["routes"]
    # nur intern → robots.txt → Wartung → Rest
    assert route[0]["handle"][-1].get("abort") is True
    assert route[1]["match"][0]["path"] == ["/robots.txt"]
    mr = route[2]
    assert _maintenance_route(route) is mr and mr["terminal"] is True
    match = mr["match"][0]
    assert match["path"] == ["/admin", "/admin/*"]
    nots = match["not"]
    assert {"remote_ip": {"ranges": ["192.168.1.0/24"]}} in nots
    assert any("vars" in n for n in nots) and any("path" in n for n in nots)
    page = _page(mr)
    assert page["status_code"] == 503 and page["body"] == "<p>de</p>"
    assert page["headers"]["Retry-After"] == ["Wed, 09 Dec 2026 22:00:00 GMT"]
    assert page["headers"]["Content-Security-Policy"] == [maint.CSP]
    # Geräte erkennen: Zertifikat erfragen, aber nicht verlangen
    policies = cfg["apps"]["http"]["servers"]["https"]["tls_connection_policies"]
    pol = next(p for p in policies if p.get("match", {}).get("sni") == ["a.example.org"])
    assert pol["client_authentication"]["mode"] == "verify_if_given"


# ---------- Zeitplan ----------


def test_due_and_retry_after() -> None:
    now = utcnow()
    assert maint.due({"start": None, "end": None}, now)
    assert not maint.due({"start": (now + timedelta(hours=1)).isoformat()}, now)
    assert not maint.due({"end": (now - timedelta(minutes=1)).isoformat()}, now)
    assert not maint.due(None, now)
    assert maint.retry_after({}) == "600"
    assert maint.retry_after({"end": "2026-12-09T22:00:00"}) == "Wed, 09 Dec 2026 22:00:00 GMT"
    assert maint.retry_after({"end": "2026-12-09T23:00:00+01:00"}).endswith("22:00:00 GMT")


# ---------- API ----------


def test_immediate_maintenance_and_end(auth_client: TestClient, caddy: FakeCaddy) -> None:
    h = _create(auth_client)
    assert h["maintenance"] is None and h["maintenance_active"] is False
    assert _maintenance_route(_routes(caddy, h["domain"])) is None

    end = (utcnow() + timedelta(hours=2)).replace(microsecond=0)
    r = auth_client.put(
        f"/api/hosts/{h['id']}/maintenance",
        json={
            "end": end.isoformat(),
            "reason": "Update auf Version 2",
            "exempt_paths": ["/api/health"],
            "exempt_internal": True,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["hosts"][0]["active"] is True and r.json()["errors"] == []
    route = _maintenance_route(_routes(caddy, h["domain"]))
    assert route is not None and "path" not in route["match"][0]  # ganzer Host
    page = _page(route)
    assert page["status_code"] == 503 and "Update auf Version 2" not in page["body"]  # Standard
    host = auth_client.get(f"/api/hosts/{h['id']}").json()
    assert host["maintenance_active"] is True and host["maintenance"]["reason"] == (
        "Update auf Version 2"
    )
    assert host["maintenance"]["own_page"] is False

    r = auth_client.delete(f"/api/hosts/{h['id']}/maintenance")
    assert r.status_code == 200 and r.json()["hosts"][0]["active"] is False
    assert _maintenance_route(_routes(caddy, h["domain"])) is None
    assert auth_client.delete(f"/api/hosts/{h['id']}/maintenance").status_code == 409
    actions = [e["action"] for e in auth_client.get("/api/audit").json()]
    for a in ("maintenance_planned", "maintenance_started", "maintenance_ended"):
        assert a in actions


def test_own_page_and_area(auth_client: TestClient, caddy: FakeCaddy) -> None:
    h = _create(auth_client)
    page = {
        "mode": "simple",
        "title": "Umbau",
        "text": "Grund: {{grund}}",
        "logo": f"data:image/png;base64,{PNG}",
    }
    r = auth_client.put(
        f"/api/hosts/{h['id']}/maintenance",
        json={"paths": ["/admin/*"], "reason": "Neue Rechte", "page": page},
    )
    assert r.status_code == 200, r.text
    route = _maintenance_route(_routes(caddy, h["domain"]))
    assert route["match"][0]["path"] == ["/admin/*"]
    body = _page(route)["body"]
    assert "Umbau" in body and "Grund: Neue Rechte" in body and "data:image/png" in body
    assert auth_client.get(f"/api/hosts/{h['id']}").json()["maintenance"]["own_page"] is True
    full = auth_client.get(f"/api/hosts/{h['id']}/maintenance").json()
    assert full["maintenance"]["page"]["title"] == "Umbau"
    # ungültige Eingaben
    bad = auth_client.put(f"/api/hosts/{h['id']}/maintenance", json={"paths": ["admin"]})
    assert bad.status_code == 422
    past = (utcnow() - timedelta(hours=1)).isoformat()
    assert (
        auth_client.put(f"/api/hosts/{h['id']}/maintenance", json={"end": past}).status_code == 422
    )
    js = {"mode": "simple", "logo": "javascript:alert(1)"}
    assert (
        auth_client.put(f"/api/hosts/{h['id']}/maintenance", json={"page": js}).status_code == 422
    )


def test_planned_maintenance_runs_on_schedule(auth_client: TestClient, caddy: FakeCaddy) -> None:
    h = _create(auth_client)
    start = utcnow() + timedelta(hours=1)
    end = start + timedelta(hours=1)
    r = auth_client.put(
        f"/api/hosts/{h['id']}/maintenance",
        json={"start": start.isoformat(), "end": end.isoformat()},
    )
    assert r.json()["hosts"][0]["active"] is False
    assert _maintenance_route(_routes(caddy, h["domain"])) is None
    with auth_client.app.state.db.sessionmaker() as db:
        assert maint.tick(db, start - timedelta(minutes=1)) == set()
        assert maint.tick(db, start + timedelta(seconds=1)) == {1}
        host = db.get(Host, h["id"])
        assert host.maintenance_active is True
        db.commit()
        assert maint.tick(db, end + timedelta(seconds=1)) == {1}
        assert host.maintenance_active is False and host.maintenance is None
        db.commit()
        started = db.query(AuditEntry).filter(AuditEntry.action == "maintenance_started").one()
    assert started.actor == "Zeitplan" and started.target == h["domain"]


def test_bulk_and_exempt_devices(auth_client: TestClient, caddy: FakeCaddy) -> None:
    a = _create(auth_client, "a.example.org")
    b = _create(auth_client, "b.example.org")
    r = auth_client.post(
        "/api/maintenance/hosts",
        json={"host_ids": [a["id"], b["id"]], "exempt_admin_devices": True, "reason": "Umzug"},
    )
    assert r.status_code == 200, r.text
    assert [x["active"] for x in r.json()["hosts"]] == [True, True]
    for d in ("a.example.org", "b.example.org"):
        assert _maintenance_route(_routes(caddy, d)) is not None
    r = auth_client.post("/api/maintenance/hosts/end", json={"host_ids": [a["id"], b["id"]]})
    assert [x["active"] for x in r.json()["hosts"]] == [False, False]
    assert _maintenance_route(_routes(caddy, "a.example.org")) is None


def test_templates(auth_client: TestClient, caddy: FakeCaddy) -> None:
    tpls = auth_client.get("/api/maintenance/templates").json()
    assert [t["name"] for t in tpls] == ["Standard", "Geplante Wartung", "Umzug"]
    page = {"mode": "simple", "title": "Eigene Vorlage", "text": "{{host}} ruht"}
    r = auth_client.post("/api/maintenance/templates", json={"name": "Ruhe", "page": page})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    dup = auth_client.post("/api/maintenance/templates", json={"name": "Ruhe", "page": page})
    assert dup.status_code == 409

    h = _create(auth_client)
    auth_client.put(f"/api/hosts/{h['id']}/maintenance", json={"template_id": tid})
    assert (
        "musik.example.org ruht" in _page(_maintenance_route(_routes(caddy, h["domain"])))["body"]
    )
    used = next(t for t in auth_client.get("/api/maintenance/templates").json() if t["id"] == tid)
    assert used["used"] == ["musik.example.org"]
    assert auth_client.delete(f"/api/maintenance/templates/{tid}").status_code == 409
    # Vorlage ändern → laufende Wartung bekommt die neue Seite
    page2 = {**page, "text": "{{host}} schläft"}
    assert (
        auth_client.put(
            f"/api/maintenance/templates/{tid}", json={"name": "Ruhe", "page": page2}
        ).status_code
        == 200
    )
    assert "schläft" in _page(_maintenance_route(_routes(caddy, h["domain"])))["body"]
    auth_client.delete(f"/api/hosts/{h['id']}/maintenance")
    assert auth_client.delete(f"/api/maintenance/templates/{tid}").status_code == 204
    # gelöschte Standard-Vorlagen kommen nicht wieder
    for t in auth_client.get("/api/maintenance/templates").json():
        auth_client.delete(f"/api/maintenance/templates/{t['id']}")
    assert auth_client.get("/api/maintenance/templates").json() == []


def test_preview(auth_client: TestClient) -> None:
    r = auth_client.post(
        "/api/maintenance/preview",
        json={"page": {"title": "Hallo {{host}}"}, "domain": "x.de", "lang": "de"},
    )
    assert r.status_code == 200
    out = r.json()
    assert "Hallo x.de" in out["html"] and out["size"] < out["max_bytes"]
    # Vorschau trägt die CSP selbst (iframe ohne Header)
    assert 'http-equiv="Content-Security-Policy"' in out["html"]
    assert "frame-ancestors" not in out["html"].split("</head>")[0]
    assert re.search(r"script-src 'sha256-", out["csp"])


def test_read_role_cannot_change(auth_client: TestClient) -> None:
    from tesseract import uiaccess

    assert not uiaccess.allowed("read", "PUT", "/api/hosts/1/maintenance")
    assert not uiaccess.allowed("read", "GET", "/api/maintenance/templates")


# ---------- Monitor, Statusseite, Benachrichtigung ----------


def test_monitor_skips_maintenance(auth_client: TestClient) -> None:
    R = monitor.Result
    fails: dict = {}
    d = "a.example.org"
    with auth_client.app.state.db.sessionmaker() as db:
        monitor.record(db, [R("host", d, False, error="x")], fails=fails)
        assert monitor.record(db, [R("host", d, False, error="x")], fails=fails) == [
            ("host", d, "down")
        ]
        # Wartung: Ausfall endet still, keine Meldung
        assert monitor.record(db, [R("host", d, None, maint=True)], fails=fails) == []
        st = db.get(MonitorState, ("host", d))
        assert st.status == "maint"
        assert db.query(Incident).filter(Incident.ended_at.is_(None)).count() == 0
        # danach: ein Fehlschlag ist noch kein Ausfall, Erfolg meldet nichts
        assert monitor.record(db, [R("host", d, False, error="x")], fails=fails) == []
        assert monitor.record(db, [R("host", d, True, 3.0)], fails=fails) == []
        assert st.status == "up"
        db.commit()
        ups = db.query(AuditEntry).filter(AuditEntry.action == "host_up").count()
    assert ups == 0


def test_status_page_shows_maintenance(auth_client: TestClient) -> None:
    auth_client.put("/api/settings/general", json={"status_page_enabled": True})
    r = auth_client.post(
        "/api/hosts",
        json={**HOST, "domain": "a.example.org", "status_public": True, "status_name": "Musik"},
    )
    hid = r.json()["host"]["id"]
    end = utcnow() + timedelta(hours=1)
    auth_client.put(f"/api/hosts/{hid}/maintenance", json={"end": end.isoformat()})
    data = auth_client.get("/api/status").json()
    svc = data["services"][0]
    assert svc["status"] == "maintenance" and svc["maintenance"]["end"]
    assert data["overall"] == "maintenance"
    # geplant: Hinweis mit Beginn
    start = utcnow() + timedelta(days=1)
    auth_client.put(
        f"/api/hosts/{hid}/maintenance",
        json={"start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat()},
    )
    svc = auth_client.get("/api/status").json()["services"][0]
    assert svc["status"] != "maintenance" and svc["maintenance"]["start"]


def test_notifications_optional(auth_client: TestClient) -> None:
    with auth_client.app.state.db.sessionmaker() as db:
        rules = get_config(db)["rules"]
    assert rules["maintenance_started"]["channels"] == []
    assert rules["maintenance_ended"]["channels"] == []
    assert rules["host_down"]["channels"] == ["ntfy"]
