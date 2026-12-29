"""Port-Übersicht, Vorschlag und Warnung bei doppelt genutztem Port (#71)."""

import threading

import pytest
from fastapi.testclient import TestClient

from tesseract import checks, ports
from tests.test_hosts import _create
from tests.test_nodes_agent import _joined, _serve_tasks


@pytest.fixture(autouse=True)
def _no_upstream_wait(monkeypatch) -> None:
    """„Ziel erreichbar“ ist hier nicht Thema und wartete sonst auf Zeitüberschreitungen."""

    async def skip(*_args):
        return checks.Check("upstream", "Ziel erreichbar", "info", "")

    monkeypatch.setattr("tesseract.api.hosts._upstream_check", skip)


def _host(c: TestClient, domain: str, host: str, port: int, **extra) -> dict:
    return _create(c, domain=domain, upstream_host=host, upstream_port=port, **extra)["host"]


def _check(c: TestClient, host: str, port: int, **extra) -> dict:
    body = {"domain": "neu.example.org", "upstream_host": host, "upstream_port": port, **extra}
    return next(x for x in c.post("/api/hosts/check", json=body).json() if x["key"] == "port")


def _servers(c: TestClient) -> dict:
    return {s["key"]: s for s in c.get("/api/ports").json()["servers"]}


def test_normalize() -> None:
    assert ports.normalize("[::1]") == ports.normalize("127.0.0.5") == "localhost"
    assert ports.normalize("FD00:0::1") == "fd00::1"
    assert ports.per_node("localhost") and ports.per_node("app1")
    assert ports.per_node("host.docker.internal")
    assert not ports.per_node("10.0.0.5") and not ports.per_node("nas.example.org")


def test_overview_and_warning(auth_client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        ports.Resolver, "lookup", lambda self, n: "10.0.0.5" if "nas" in n else None
    )
    a = _host(auth_client, "a.example.org", "10.0.0.5", 8080)
    _host(auth_client, "b.example.org", "10.0.0.6", 8080)
    _host(auth_client, "c.example.org", "nas.example.net", 8081, enabled=False)
    _host(auth_client, "d.example.org", "10.0.0.10", 90, draft=True)

    servers = _servers(auth_client)
    # nach Zahlenwert geordnet, Name mit seiner IP zusammengefasst
    assert list(servers) == ["10.0.0.5", "10.0.0.6", "10.0.0.10"]
    five = servers["10.0.0.5"]
    assert five["names"] == ["nas.example.net"]
    assert [p["port"] for p in five["ports"]] == [8080, 8081]
    assert five["ports"][1]["uses"][0]["state"] == "off"
    assert servers["10.0.0.10"]["ports"][0]["uses"][0]["state"] == "draft"

    # gleiche Adresse und gleicher Port: Warnung mit Host und freiem Port
    c = _check(auth_client, "10.0.0.5", 8080)
    assert c["status"] == "warn" and "a.example.org" in c["detail"]
    assert c["hosts"] == [{"id": a["id"], "domain": "a.example.org"}] and c["port"] == 8082
    # auch deaktivierte Hosts zählen, über den Namen ebenso
    assert "c.example.org (deaktiviert)" in _check(auth_client, "10.0.0.5", 8081)["detail"]
    assert _check(auth_client, "nas.example.net", 8080)["status"] == "warn"
    # gleicher Port auf einem anderen Server, eigener Host beim Bearbeiten: kein Konflikt
    assert _check(auth_client, "10.0.0.7", 8080)["status"] == "ok"
    assert _check(auth_client, "10.0.0.5", 8080, exclude_id=a["id"])["status"] == "ok"


def test_names_count_per_node(auth_client: TestClient) -> None:
    _agent, created = _joined(auth_client)
    other = created["node"]["id"]
    _host(auth_client, "a.example.org", "127.0.0.1", 3000)
    _host(auth_client, "b.example.org", "app1", 8080)
    assert _check(auth_client, "localhost", 3000)["status"] == "warn"
    assert _check(auth_client, "localhost", 3000, node_id=other)["status"] == "ok"
    assert _check(auth_client, "app1", 8080, node_id=other)["status"] == "ok"
    assert _check(auth_client, "app2", 8080)["status"] == "ok"
    assert _check(auth_client, "app1", 8080)["status"] == "warn"


def test_docker_ports_from_agent(auth_client: TestClient) -> None:
    agent, created = _joined(auth_client)
    node_id = created["node"]["id"]
    auth_client.put("/api/settings/general", json={"docker_enabled": True})
    node = {"name": "pi-eltern", "location": "", "public_ips": ["203.0.113.9"]}
    assert auth_client.put(f"/api/nodes/{node_id}", json=node).status_code == 200
    agent.post(
        "/api/agent/status",
        {
            "agent_version": "1.48.0",
            "published": [
                {"name": "db", "port": 5432, "local": True},
                {"name": "web", "port": 8000, "local": False},
                {"name": "kaputt", "port": 99999},
            ],
        },
    )
    r = auth_client.get("/api/ports").json()
    assert r["docker_nodes"] == ["pi-eltern"]
    local = next(s for s in r["servers"] if s["address"] == "localhost")
    assert [p["port"] for p in local["ports"]] == [5432, 8000]
    # die Adresse des Nodes kennt nur Ports, die nicht bloß auf 127.0.0.1 hören
    c = _check(auth_client, "203.0.113.9", 8000, node_id=node_id)
    assert c["status"] == "warn" and "Container web" in c["detail"] and c["hosts"] == []
    assert _check(auth_client, "203.0.113.9", 5432, node_id=node_id)["status"] == "ok"


def test_reservations(auth_client: TestClient) -> None:
    body = {"address": "10.0.0.5", "port": 5432, "note": "Datenbank", "node_id": 1}
    item = auth_client.post("/api/ports/reservations", json=body).json()
    assert item["node_id"] is None  # IP-Adressen gelten überall
    assert auth_client.post("/api/ports/reservations", json=body).status_code == 409
    assert "Datenbank (reserviert)" in _check(auth_client, "10.0.0.5", 5432)["detail"]
    r = auth_client.post("/api/ports/reservations", json={**body, "address": "db", "node_id": None})
    assert r.status_code == 422
    assert auth_client.delete(f"/api/ports/reservations/{item['id']}").status_code == 204
    assert auth_client.delete(f"/api/ports/reservations/{item['id']}").status_code == 404
    assert _servers(auth_client) == {}


def test_suggest(auth_client: TestClient, monkeypatch) -> None:
    _host(auth_client, "a.example.org", "10.0.0.5", 8000)
    answers = {8001: (True, 1, None), 8002: (False, None, "Connection refused")}
    probed = []

    def fake(host, port, timeout):
        probed.append(port)
        return answers.get(port, (False, None, "timed out"))

    monkeypatch.setattr("tesseract.monitor.tcp_check", fake)
    url, body = "/api/ports/suggest", {"address": "10.0.0.5", "node_id": 1}
    r = auth_client.post(url, json=body).json()
    assert r == {"port": 8002, "checked": True, "skipped": [8001]} and probed == [8001, 8002]
    # keine Antwort: Vorschlag, aber nicht geprüft
    r = auth_client.post(url, json={**body, "start": 9000, "end": 9000}).json()
    assert r == {"port": 9000, "checked": False, "skipped": []}
    # Bereich voll, falscher Bereich
    assert auth_client.post(url, json={**body, "start": 8000, "end": 8001}).json()["port"] is None
    assert auth_client.post(url, json={**body, "start": 9, "end": 1}).status_code == 422
    # localhost lässt sich vom Controller aus nicht prüfen
    probed.clear()
    r = auth_client.post(url, json={**body, "address": "localhost"}).json()
    assert r["port"] == 8000 and r["checked"] is False and probed == []


def test_suggest_asks_the_node(auth_client: TestClient) -> None:
    agent, created = _joined(auth_client)
    body = {"address": "10.0.0.5", "node_id": created["node"]["id"]}
    agent.post("/api/agent/status", {"agent_version": "1.0.0"})
    r = auth_client.post("/api/ports/suggest", json=body).json()
    assert r["port"] == 8000 and r["checked"] is False
    agent.post("/api/agent/status", {"agent_version": "1.48.0"})
    out: dict = {}
    t = threading.Thread(
        target=lambda: out.update(auth_client.post("/api/ports/suggest", json=body).json())
    )
    t.start()
    _serve_tasks(agent, lambda task: {"ok": False, "error": "Connection refused"})
    t.join(timeout=15)
    assert out == {"port": 8000, "checked": True, "skipped": []}


def test_slow_dns_does_not_block(auth_client: TestClient, monkeypatch) -> None:
    done = threading.Event()
    monkeypatch.setattr(ports, "DNS_WAIT", 0.1)
    monkeypatch.setattr(ports.Resolver, "lookup", lambda self, n: done.wait(3) and None)
    _host(auth_client, "a.example.org", "langsam.example.net", 80)
    try:
        assert list(_servers(auth_client)) == ["langsam.example.net"]
    finally:
        done.set()
