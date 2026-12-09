"""Nodes aus dem Controller aktualisieren (#30): Warteschlange, Staffelung, Ergebnis, Erinnerung."""

from datetime import timedelta

from fastapi.testclient import TestClient

from tesseract import __version__, nodeupdate, reminders
from tesseract.db.models import AuditEntry, Node, Setting, utcnow
from tests.test_nodes_agent import Agent, _ca, _new_node, _node

OLD = "0.0.1"


def _agent(c: TestClient, name: str) -> tuple[Agent, int]:
    created = _new_node(c, name)
    agent = Agent(c, created["join"]["token"])
    node_id = created["node"]["id"]
    assert c.post(f"/api/nodes/{node_id}/approve").status_code == 200
    agent.connect()
    return agent, node_id


def _status(agent: Agent, version: str = OLD, **updater) -> dict:
    body = {"agent_version": version, "updater": {"available": True, **updater}}
    r = agent.post("/api/agent/status", body)
    assert r.status_code == 200, r.text
    return r.json()


def test_parse_and_outdated() -> None:
    assert nodeupdate.parse("1.37.0") == (1, 37, 0)
    assert nodeupdate.parse("v2.0.1") == (2, 0, 1)
    assert nodeupdate.parse("latest") is None and nodeupdate.parse(None) is None


def test_blockers(auth_client: TestClient) -> None:
    _ca(auth_client)
    local = _node(auth_client, 1)
    assert local["update_available"] is False and "lokale Node" in local["update_blocker"]
    assert auth_client.post("/api/nodes/1/update").status_code == 409

    agent, nid = _agent(auth_client, "pi-a")
    # ohne Updater: Befehl zum Aktualisieren von Hand
    agent.post("/api/agent/status", {"agent_version": OLD})
    n = _node(auth_client, nid)
    assert n["update_available"] is True and n["updater"] is False
    assert "kein Updater" in n["update_blocker"]
    r = auth_client.post(f"/api/nodes/{nid}/update")
    assert r.status_code == 409 and "kein Updater" in r.json()["detail"]
    info = auth_client.get("/api/nodes/update-info").json()
    assert info["controller_version"] == __version__
    assert info["outdated"] == 1 and info["eligible"] == 0
    assert "--update" in info["command"] and "node.sh" in info["command"]

    # aktuelle Version: nichts zu tun
    _status(agent, __version__)
    n = _node(auth_client, nid)
    assert n["update_available"] is False and "schon auf dem Stand" in n["update_blocker"]


def test_update_one_success(auth_client: TestClient) -> None:
    _ca(auth_client)
    agent, nid = _agent(auth_client, "pi-a")
    assert _status(agent)["update_to"] is None
    assert auth_client.get("/api/nodes/update-info").json()["eligible"] == 1

    n = auth_client.post(f"/api/nodes/{nid}/update").json()
    assert n["update_state"] == "requested" and n["update_target"] == __version__
    assert auth_client.post(f"/api/nodes/{nid}/update").status_code == 409  # läuft schon

    # Agent bekommt die Version, übergibt sie dem Updater
    assert _status(agent)["update_to"] == __version__
    assert _status(agent, requested=__version__)["update_to"] == __version__
    # neuer Agent meldet sich mit der neuen Version
    assert _status(agent, __version__, result=f"ok {__version__}")["update_to"] is None
    n = _node(auth_client, nid)
    assert n["update_state"] == "done" and n["update_available"] is False
    actions = [
        e["action"]
        for e in auth_client.get("/api/audit").json()
        if e["action"].startswith("node_update")
    ]
    assert set(actions) == {"node_update_started", "node_update_done"}


def test_old_result_does_not_fail_new_attempt(auth_client: TestClient) -> None:
    _ca(auth_client)
    agent, nid = _agent(auth_client, "pi-a")
    _status(agent)
    auth_client.post(f"/api/nodes/{nid}/update")
    # alte Fehlermeldung, aber der Agent hat die Version noch nicht übergeben
    _status(agent, result=f"fehler {__version__} Images nicht ladbar")
    assert _node(auth_client, nid)["update_state"] == "requested"
    # jetzt übergeben und gescheitert → failed
    _status(agent, requested=__version__, result=f"zurueck {__version__} Agent meldet sich nicht")
    n = _node(auth_client, nid)
    assert n["update_state"] == "failed" and n["update_message"] == "Agent meldet sich nicht"
    # erneut versuchen geht
    assert auth_client.post(f"/api/nodes/{nid}/update").status_code == 200


def test_update_all_staggered_and_stops_on_failure(auth_client: TestClient) -> None:
    _ca(auth_client)
    a, aid = _agent(auth_client, "pi-a")
    b, bid = _agent(auth_client, "pi-b")
    c, cid = _agent(auth_client, "pi-c")
    for ag in (a, b, c):
        _status(ag)
    r = auth_client.post("/api/nodes/update-all")
    assert r.status_code == 200 and len(r.json()) == 3
    states = {n["id"]: n["update_state"] for n in auth_client.get("/api/nodes").json()}
    assert states[aid] == "requested" and states[bid] == states[cid] == "queued"
    assert _status(b)["update_to"] is None  # wartet noch

    # a fertig → b ist dran
    _status(a, __version__)
    assert _status(b)["update_to"] == __version__
    # b scheitert → c wird nicht mehr angefasst
    _status(b, requested=__version__, result=f"fehler {__version__} Images nicht ladbar")
    states = {n["id"]: n for n in auth_client.get("/api/nodes").json()}
    assert states[aid]["update_state"] == "done"
    assert states[bid]["update_state"] == "failed"
    assert states[cid]["update_state"] is None and "pi-b" in states[cid]["update_message"]
    assert _status(c)["update_to"] is None


def test_timeout(auth_client: TestClient) -> None:
    _ca(auth_client)
    agent, nid = _agent(auth_client, "pi-a")
    _status(agent)
    auth_client.post(f"/api/nodes/{nid}/update")
    with auth_client.app.state.db.sessionmaker() as db:
        node = db.get(Node, nid)
        node.update_requested_at = utcnow() - timedelta(minutes=11)
        db.commit()
    n = _node(auth_client, nid)
    assert n["update_state"] == "failed" and "10 Minuten" in n["update_message"]


def test_reminder_for_outdated_node(auth_client: TestClient) -> None:
    _ca(auth_client)
    agent, nid = _agent(auth_client, "pi-a")
    agent.post("/api/agent/status", {"agent_version": OLD})
    with auth_client.app.state.db.sessionmaker() as db:
        assert reminders.check(db) == []  # erst merken, seit wann
        db.commit()
        row = db.get(Setting, "reminders")
        key = f"outdated-seen:{nid}:{__version__}"
        since = (utcnow() - timedelta(days=4)).isoformat(timespec="seconds")
        row.value = {**row.value, key: since}
        db.commit()
        assert reminders.check(db) == [f"outdated:{nid}:{__version__}"]
        db.commit()
        assert reminders.check(db) == []
        entry = db.query(AuditEntry).filter(AuditEntry.action == "node_outdated").one()
    assert entry.target == "pi-a" and entry.details["version"] == OLD
