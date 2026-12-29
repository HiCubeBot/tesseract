"""Aufgabe „service“: Läuft der Dienst auf dem Node?"""

import socket

import httpx

from tesseract_agent.agent import task_service

HEALTH = {"status": "up", "details": {"chromium": {"status": "up"}}}


def _t(handler):
    return httpx.MockTransport(handler)


def test_preview_uses_own_service() -> None:
    seen = []

    def handler(r: httpx.Request) -> httpx.Response:
        seen.append(str(r.url))
        return (
            httpx.Response(200, text="9.17.1")
            if r.url.path == "/version"
            else httpx.Response(200, json=HEALTH)
        )

    params = {"service": "preview", "url": "http://controller-seite:3000"}
    r = task_service(params, "http://gotenberg:3000", _t(handler))
    assert r["ok"] and r["version"] == "9.17.1"
    assert all(u.startswith("http://gotenberg:3000/") for u in seen)
    assert task_service(params, "")["reason"] == "none"


def test_reasons() -> None:
    def dns(_r):
        raise httpx.ConnectError("x") from socket.gaierror(-2, "unbekannt")

    def refused(_r):
        raise httpx.ConnectError("x") from ConnectionRefusedError()

    params = {"service": "anubis", "url": "http://anubis:8923"}
    assert task_service(params, "", _t(dns))["reason"] == "dns"
    assert task_service(params, "", _t(refused))["reason"] == "refused"
    # antwortet auf alles mit einer Webseite: nicht Anubis – und der Inhalt bleibt hier
    page = task_service(params, "", _t(lambda r: httpx.Response(200, text="<html>geheim</html>")))
    assert page == {"ok": False, "reason": "wrong", "code": 200}
    ok = task_service(params, "", _t(lambda r: httpx.Response(200, text="User-agent: GPTBot")))
    assert ok["ok"]
    assert task_service({"service": "ssh", "url": "http://x"}, "")["ok"] is False
    assert task_service({**params, "url": "file:///etc/passwd"}, "")["ok"] is False
