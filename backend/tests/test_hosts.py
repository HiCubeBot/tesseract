from fastapi.testclient import TestClient

from tests.conftest import FakeCaddy

HOST = {
    "domain": "Musik.Example.org",
    "node_id": 1,
    "upstream_scheme": "http",
    "upstream_host": "10.0.1.20",
    "upstream_port": 4533,
}


def _create(client: TestClient, **kw) -> dict:
    r = client.post("/api/hosts", json={**HOST, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _domains(config: dict) -> list[str]:
    routes = config["apps"]["http"]["servers"]["https"]["routes"]
    return [r["match"][0]["host"][0] for r in routes]


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/hosts").status_code == 401


def test_create_applies_config(auth_client: TestClient, caddy: FakeCaddy) -> None:
    saved = _create(auth_client)
    assert saved["host"]["domain"] == "musik.example.org"
    assert saved["host"]["node"]["name"] == "local"
    assert saved["apply"] == {"ok": True, "error": None, "skipped": False}
    assert _domains(caddy.last) == ["tesseract.example.org", "musik.example.org"]

    nodes = auth_client.get("/api/nodes").json()
    assert nodes[0]["hosts"] == 1 and nodes[0]["in_sync"] is True


def test_draft_is_not_applied(auth_client: TestClient, caddy: FakeCaddy) -> None:
    saved = _create(auth_client, draft=True)
    assert saved["apply"]["skipped"] is True
    assert caddy.loaded == []


def test_validation(auth_client: TestClient) -> None:
    bad = [
        {"domain": "nicht gültig"},
        {"upstream_host": "http://10.0.0.1"},
        {"upstream_port": 0},
        {"node_id": 99},
        {"domain": "tesseract.example.org"},
    ]
    for patch in bad:
        r = auth_client.post("/api/hosts", json={**HOST, **patch})
        assert r.status_code in (409, 422), (patch, r.status_code)


def test_duplicate_domain(auth_client: TestClient) -> None:
    _create(auth_client)
    assert auth_client.post("/api/hosts", json=HOST).status_code == 409


def test_update_versions_and_restore(auth_client: TestClient, caddy: FakeCaddy) -> None:
    host_id = _create(auth_client)["host"]["id"]

    r = auth_client.put(f"/api/hosts/{host_id}", json={**HOST, "upstream_port": 4534})
    assert r.json()["host"]["version"] == 2

    # Unveränderte Daten erzeugen keine neue Version
    r = auth_client.put(f"/api/hosts/{host_id}", json={**HOST, "upstream_port": 4534})
    assert r.json()["host"]["version"] == 2 and r.json()["apply"]["skipped"]

    versions = auth_client.get(f"/api/hosts/{host_id}/versions").json()
    assert [v["version"] for v in versions] == [2, 1]
    assert versions[0]["changes"] == [{"field": "upstream_port", "before": 4533, "after": 4534}]
    assert versions[0]["current"] is True

    detail = auth_client.get(f"/api/hosts/{host_id}/versions/2").json()
    assert "4534" in str(detail["route"]) and "4533" in str(detail["previous_route"])

    r = auth_client.post(f"/api/hosts/{host_id}/versions/1/restore")
    assert r.status_code == 200
    assert r.json()["host"]["version"] == 3
    assert r.json()["host"]["upstream_port"] == 4533
    assert "10.0.1.20:4533" in str(caddy.last)

    audit = [e["action"] for e in auth_client.get("/api/audit").json()]
    assert audit[:3] == ["host_restored", "host_updated", "host_created"]


def test_delete(auth_client: TestClient, caddy: FakeCaddy) -> None:
    host_id = _create(auth_client)["host"]["id"]
    assert auth_client.delete(f"/api/hosts/{host_id}").json()["ok"] is True
    assert _domains(caddy.last) == ["tesseract.example.org"]
    assert auth_client.get(f"/api/hosts/{host_id}").status_code == 404


def test_apply_error_is_reported(auth_client: TestClient, caddy: FakeCaddy) -> None:
    caddy.fail_with = "loading config: kaputt"
    saved = _create(auth_client)
    assert saved["apply"]["ok"] is False
    assert "kaputt" in saved["apply"]["error"]
    node = auth_client.get("/api/nodes").json()[0]
    assert node["in_sync"] is False and "kaputt" in node["last_apply_error"]

    caddy.fail_with = None
    assert auth_client.post("/api/nodes/1/apply").json() == {"ok": True, "error": None}


def test_checks(auth_client: TestClient) -> None:
    _create(auth_client)
    r = auth_client.post(
        "/api/hosts/check",
        json={"domain": "musik.example.org", "upstream_host": "127.0.0.1", "upstream_port": 1},
    )
    by_key = {c["key"]: c for c in r.json()}
    assert by_key["domain_free"]["status"] == "bad"
    assert by_key["upstream"]["status"] == "warn"
    assert "dns" in by_key


def test_settings(auth_client: TestClient, caddy: FakeCaddy) -> None:
    _create(auth_client)
    r = auth_client.put(
        "/api/settings/general",
        json={"acme_email": "admin@example.org"},
    )
    assert r.status_code == 200
    assert r.json()["controller_domain"] == "tesseract.example.org"
    issuer = caddy.last["apps"]["tls"]["automation"]["policies"][0]["issuers"][0]
    assert issuer["email"] == "admin@example.org"


def test_settings_partial_update(auth_client: TestClient) -> None:
    auth_client.put(
        "/api/settings/general",
        json={"waf_default_mode": "block", "authelia_url": "http://authelia:9091"},
    )
    # Seite „Allgemein“ schickt nur ihre Felder – der Rest bleibt erhalten
    r = auth_client.put("/api/settings/general", json={"acme_email": "x@example.org"})
    g = r.json()
    assert g["acme_email"] == "x@example.org"
    assert g["waf_default_mode"] == "block"
    assert g["authelia_url"] == "http://authelia:9091"


def test_upstream_https_insecure(auth_client: TestClient, caddy: FakeCaddy) -> None:
    import json

    saved = _create(
        auth_client, upstream_scheme="https", upstream_port=8006, upstream_insecure=True
    )
    assert saved["host"]["upstream_insecure"] is True
    raw = json.dumps(caddy.last)
    assert '"tls": {"insecure_skip_verify": true}' in raw
    versions = auth_client.get(f"/api/hosts/{saved['host']['id']}/versions").json()
    assert versions[0]["snapshot"]["upstream_insecure"] is True


def test_missing_modules_refused(auth_client: TestClient) -> None:
    with auth_client.app.state.db.sessionmaker() as db:
        from tesseract.db.models import Node

        db.get(Node, 1).modules = ["dns.providers.cloudflare"]
        db.commit()
    r = auth_client.post("/api/hosts", json={**HOST, "waf_mode": "block"})
    assert r.status_code == 409 and "Coraza" in r.json()["detail"]
    # ohne WAF geht es; als Entwurf auch mit WAF
    assert auth_client.post("/api/hosts", json={**HOST, "waf_mode": "off"}).status_code == 201
    draft = {**HOST, "domain": "entwurf.example.org", "waf_mode": "block", "draft": True}
    assert auth_client.post("/api/hosts", json=draft).status_code == 201
    # Ändern auf WAF wird ebenfalls abgelehnt, der alte Stand bleibt
    host = next(h for h in auth_client.get("/api/hosts").json() if not h["draft"])
    r = auth_client.put(f"/api/hosts/{host['id']}", json={**HOST, "waf_mode": "detect"})
    assert r.status_code == 409
    assert auth_client.get(f"/api/hosts/{host['id']}").json()["waf_mode"] == "off"
    # Wildcard braucht DNS-01 – das Modul ist da
    wild = {**HOST, "domain": "*.example.org", "tls_challenge": "dns", "waf_mode": "off"}
    assert auth_client.post("/api/hosts", json=wild).status_code in (201, 409)


def test_dns_check_uses_ips_of_chosen_node(auth_client: TestClient, monkeypatch) -> None:
    import socket

    from tesseract.db.models import Node

    def fake(domain, *a, **kw):
        ip = {"musik.example.org": "203.0.113.7", "pi.example.org": "198.51.100.9"}[domain]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    db = auth_client.app.state.db.sessionmaker()
    remote = Node(name="pi-eltern", kind="agent")
    db.add(remote)
    db.commit()
    remote_id = remote.id
    local = db.query(Node).filter(Node.kind == "local").first()
    local_id = local.id
    db.close()

    def dns(domain: str, node_id: int | None = None) -> dict:
        r = auth_client.post("/api/hosts/check", json={"domain": domain, "node_id": node_id})
        return next(c for c in r.json() if c["key"] == "dns")

    # ohne IPs: nur Auflösung
    assert "Nodes › Bearbeiten" in dns("musik.example.org")["detail"]

    r = auth_client.put(
        f"/api/nodes/{local_id}", json={"name": local.name, "public_ips": ["203.0.113.7"]}
    )
    assert r.status_code == 200 and r.json()["public_ips"] == ["203.0.113.7"]
    r = auth_client.put(
        f"/api/nodes/{remote_id}",
        json={"name": "pi-eltern", "public_ips": ["198.51.100.9", " ", "198.51.100.9"]},
    )
    assert r.json()["public_ips"] == ["198.51.100.9"]
    bad = auth_client.put(
        f"/api/nodes/{remote_id}", json={"name": "pi-eltern", "public_ips": ["x"]}
    )
    assert bad.status_code == 422

    assert dns("musik.example.org")["status"] == "ok"  # lokaler Node
    assert dns("pi.example.org", remote_id)["status"] == "ok"
    wrong = dns("musik.example.org", remote_id)
    assert wrong["status"] == "warn" and "pi-eltern" in wrong["title"]
    # Bearbeiten ohne IP-Feld lässt sie stehen
    auth_client.put(f"/api/nodes/{remote_id}", json={"name": "pi-eltern", "location": "Eltern"})
    node = next(n for n in auth_client.get("/api/nodes").json() if n["id"] == remote_id)
    assert node["public_ips"] == ["198.51.100.9"] and node["location"] == "Eltern"


def test_notes_without_new_version(auth_client: TestClient) -> None:
    h = auth_client.post("/api/hosts", json=HOST).json()["host"]
    assert h["notes"] == []
    url = f"/api/hosts/{h['id']}"
    r = auth_client.put(f"{url}/notes", json={"notes": ["  Login  im Tresor ", "", "VLAN 20"]})
    assert r.json()["notes"] == ["Login im Tresor", "VLAN 20"]
    got = auth_client.get(url).json()
    assert got["notes"] == ["Login im Tresor", "VLAN 20"] and got["version"] == h["version"]
    # Speichern des Hosts lässt die Notizen stehen
    auth_client.put(url, json={**HOST, "compression": True})
    assert auth_client.get(url).json()["notes"] == ["Login im Tresor", "VLAN 20"]
    assert auth_client.put(f"{url}/notes", json={"notes": ["x" * 501]}).status_code == 422
    assert auth_client.get("/api/audit").json()[1]["action"] == "host_notes_updated"
