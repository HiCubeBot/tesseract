"""Verbindungsstand der Integrationen (#73)."""

import json
import re
import socket
import threading
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from tesseract import integrations as svc
from tests.test_hosts import HOST
from tests.test_nodes_agent import _joined, _serve_tasks

UP = {"status": "up", "details": {"chromium": {"status": "up"}, "libreoffice": {"status": "up"}}}


def _serve(c: TestClient, handler) -> None:
    c.app.state.integration_transport = httpx.MockTransport(handler)


def _gotenberg(r: httpx.Request) -> httpx.Response:
    return (
        httpx.Response(200, text="9.17.1")
        if r.url.path == "/version"
        else httpx.Response(200, json=UP)
    )


def _test(c: TestClient, kind: str, **body) -> dict:
    r = c.post(f"/api/integrations/{kind}/test", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_state_after_saving(auth_client: TestClient) -> None:
    assert _test(auth_client, "preview") == {"configured": False, "saved": True, "results": []}
    auth_client.put("/api/settings/general", json={"preview_url": "http://gotenberg:3000"})
    # gespeichert, aber noch nicht geprüft
    assert auth_client.get("/api/integrations").json()["preview"] == {
        "configured": True,
        "results": [],
    }
    _serve(auth_client, _gotenberg)
    (r,) = _test(auth_client, "preview")["results"]
    assert (r["node"], r["status"], r["version"]) == ("local", "ok", "9.17.1") and r["at"]
    assert auth_client.get("/api/integrations").json()["preview"]["results"] == [r]
    # neue Adresse: alter Stand zählt nicht mehr
    auth_client.put("/api/settings/general", json={"preview_url": "http://anders:3000"})
    assert auth_client.get("/api/integrations").json()["preview"]["results"] == []


def test_unsaved_address_is_not_remembered(auth_client: TestClient) -> None:
    _serve(auth_client, _gotenberg)
    r = _test(auth_client, "preview", url="http://neu:3000/")
    assert r["results"][0]["status"] == "ok" and r["saved"] is False
    assert auth_client.get("/api/integrations").json()["preview"]["configured"] is False
    r = auth_client.post("/api/integrations/preview/test", json={"url": "file:///etc/passwd"})
    assert r.status_code == 422
    assert auth_client.post("/api/integrations/ssh/test", json={}).status_code == 422


@pytest.mark.parametrize(
    ("kind", "answer", "text"),
    [
        ("preview", httpx.Response(200, text="<h1>geheime Seite</h1>"), "Antwort passt nicht"),
        ("preview", httpx.Response(200, json={"status": "up", "details": {}}), "ohne Chromium"),
        (
            "preview",
            httpx.Response(
                503, json={"status": "down", "details": {"chromium": {"status": "down"}}}
            ),
            "Chromium startet nicht",
        ),
        ("anubis", httpx.Response(200, text="<html>User-agent: x</html>"), "Antwort passt nicht"),
        ("anubis", httpx.Response(200, text="User-agent: GPTBot\nDisallow: /"), "verbunden"),
        ("authelia", httpx.Response(200, json={"status": "OK"}), "verbunden"),
        ("authelia", httpx.Response(404), "Antwort passt nicht"),
        ("anubis", socket.gaierror(-2, "x"), "Name nicht gefunden"),
        ("anubis", ConnectionRefusedError(), "Verbindung abgelehnt"),
        ("authelia", httpx.ReadTimeout("x"), "keine Antwort"),
        ("authelia", OSError("x"), "nicht erreichbar"),
    ],
)
def test_reasons(auth_client: TestClient, kind: str, answer, text: str) -> None:
    def handler(_r: httpx.Request) -> httpx.Response:
        if isinstance(answer, httpx.TimeoutException):
            raise answer
        if isinstance(answer, OSError):
            raise httpx.ConnectError("roher Text") from answer
        return answer

    _serve(auth_client, handler)
    (r,) = _test(auth_client, kind, url="http://dienst:1234")["results"]
    assert text in r["text"] and bool(r["hint"]) == (r["status"] == "bad")
    # Inhalt der Antwort und rohe Meldungen kommen nicht durch
    assert "geheim" not in json.dumps(r) and "roher Text" not in json.dumps(r)


def test_per_node(auth_client: TestClient) -> None:
    agent, created = _joined(auth_client)
    host = {**HOST, "node_id": created["node"]["id"], "bot_protection": True}
    auth_client.put("/api/settings/general", json={"anubis_url": "http://anubis:8923"})
    assert auth_client.post("/api/hosts", json=host).status_code == 201
    agent.post("/api/agent/status", {"agent_version": "1.48.0"})
    (r,) = _test(auth_client, "anubis")["results"]
    assert r["node"] == "pi-eltern" and r["status"] == "unknown" and r["text"] == "Agent zu alt"

    agent.post("/api/agent/status", {"agent_version": "1.49.0"})
    out: dict = {}
    t = threading.Thread(target=lambda: out.update(_test(auth_client, "anubis")))
    t.start()
    seen = _serve_tasks(agent, lambda task: {"ok": False, "reason": "dns"})
    t.join(timeout=15)
    assert seen[0]["kind"] == "service"
    assert seen[0]["params"] == {"service": "anubis", "url": "http://anubis:8923"}
    (r,) = out["results"]
    assert r["status"] == "bad" and "Compose-Profil „anubis“" in r["hint"]


def test_logstore(auth_client: TestClient) -> None:
    answers = [httpx.Response(204), httpx.Response(404, text="geheim")]
    auth_client.app.state.loki_transport = httpx.MockTransport(lambda _r: answers.pop(0))
    auth_client.put("/api/settings/observability", json={"loki_url": "http://loki:3100"})
    assert _test(auth_client, "logstore")["results"][0]["status"] == "ok"
    (r,) = _test(auth_client, "logstore")["results"]
    assert r["status"] == "bad" and "geheim" not in json.dumps(r)
    # der laufende Versand ist aktueller als der letzte Test
    auth_client.app.state.logs.loki.last_error = "kaputt"
    (r,) = auth_client.get("/api/integrations").json()["logstore"]["results"]
    assert r["text"] == "Versand gestört"


def test_cloudflare(auth_client: TestClient) -> None:
    state = {"success": True, "result": [{"id": "z"}]}
    auth_client.app.state.dns_transport = httpx.MockTransport(
        lambda _r: httpx.Response(200, json=state)
    )
    assert _test(auth_client, "cloudflare")["configured"] is False
    auth_client.put("/api/settings/general", json={"cloudflare_token": "geheimes-token"})
    assert _test(auth_client, "cloudflare")["results"][0]["status"] == "ok"
    state["result"] = []
    assert "keine Domain" in _test(auth_client, "cloudflare")["results"][0]["text"]
    state.update(success=False, errors=[{"message": "Invalid", "code": 1000}])
    assert _test(auth_client, "cloudflare")["results"][0]["text"] == "Token abgelehnt"


def test_messages_are_translated() -> None:
    path = Path(__file__).parents[2] / "frontend/src/lib/i18n/en.api.json"
    known = json.loads(path.read_text(encoding="utf-8"))
    patterns = [re.sub(r"\\\{\d\\\}", ".+", re.escape(k)) for k in known]
    reasons = (
        "none",
        "dns",
        "refused",
        "timeout",
        "tls",
        "wrong",
        "no_chromium",
        "chromium_down",
        "",
    )
    for kind in ("preview", "anubis", "authelia", "logstore"):
        for reason in reasons:
            r = svc.explain(kind, "local", {"reason": reason})
            assert r.text in known, r.text
            if kind != "logstore" or reason != "wrong":
                assert any(re.fullmatch(p, r.hint) for p in patterns), r.hint
