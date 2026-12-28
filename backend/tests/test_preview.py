"""Vorschaubilder der Hosts: Aufnahme über Gotenberg, Agent-Aufgabe, Fälligkeit."""

import asyncio
import base64
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from tesseract import preview
from tesseract.db.models import Host, HostPreview, utcnow
from tests.test_hosts import HOST

JPEG = b"\xff\xd8\xff\xe0bild"


def _setup(client: TestClient, handler) -> int:
    client.app.state.preview_transport = httpx.MockTransport(handler)
    r = client.put("/api/settings/general", json={"preview_url": "http://gotenberg:3000/"})
    assert r.status_code == 200 and r.json()["preview_url"] == "http://gotenberg:3000"
    return client.post("/api/hosts", json=HOST).json()["host"]["id"]


def test_off_by_default(auth_client: TestClient) -> None:
    hid = auth_client.post("/api/hosts", json=HOST).json()["host"]["id"]
    assert auth_client.get(f"/api/hosts/{hid}/preview").json()["enabled"] is False
    assert auth_client.post(f"/api/hosts/{hid}/preview").status_code == 409
    assert auth_client.get(f"/api/hosts/{hid}/preview/image").status_code == 404


def test_screenshot_kept_on_error(auth_client: TestClient) -> None:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.headers["content-type"], request.read()))
        return httpx.Response(200, content=JPEG) if len(seen) == 1 else httpx.Response(503)

    hid = _setup(auth_client, handler)
    r = auth_client.post(f"/api/hosts/{hid}/preview").json()
    assert r["image"] is True and r["error"] is None
    path, ctype, body = seen[0]
    assert path == "/forms/chromium/screenshot/url" and ctype.startswith("multipart/form-data")
    target = f"{HOST['upstream_scheme']}://{HOST['upstream_host']}:{HOST['upstream_port']}/"
    assert target.encode() in body
    # Anmeldeseiten (401/403) aufnehmen, bei 5xx das alte Bild behalten
    assert b"failOnHttpStatusCodes" in body and b"[599]" in body
    img = auth_client.get(f"/api/hosts/{hid}/preview/image")
    assert img.content == JPEG and img.headers["content-type"] == "image/jpeg"
    # Fehler: Bild bleibt, Grund steht dabei
    r = auth_client.post(f"/api/hosts/{hid}/preview").json()
    assert r["image"] is True and "503" in r["error"]


def test_only_jpeg(auth_client: TestClient) -> None:
    hid = _setup(auth_client, lambda _: httpx.Response(200, content=b"<script>"))
    r = auth_client.post(f"/api/hosts/{hid}/preview").json()
    assert r["image"] is False and r["error"]


def test_due(auth_client: TestClient) -> None:
    hid = _setup(auth_client, lambda _: httpx.Response(200, content=JPEG))
    now = utcnow()
    with auth_client.app.state.db.sessionmaker() as db:
        assert preview.due(db) == [hid]
        url = preview.target_url(db.get(Host, hid))
        row = HostPreview(host_id=hid, url=url, image=JPEG, taken_at=now, tried_at=now)
        db.add(row)
        db.flush()
        assert preview.due(db, now) == []
        assert preview.due(db, now + timedelta(hours=25)) == [hid]
        row.taken_at = None  # Fehlschlag: erst nach der Pause erneut
        db.flush()
        assert preview.due(db, now + timedelta(hours=1)) == []
        row.url = "http://alt:1/"  # Ziel geändert: sofort
        db.flush()
        assert preview.due(db, now) == [hid]


def test_agent_capture(auth_client: TestClient) -> None:
    class Broker:
        reply: dict | None = {"ok": True, "image": base64.b64encode(JPEG).decode()}

        async def run(self, node_id, kind, params, timeout):
            assert (node_id, kind, params["url"]) == (7, "preview", "http://x:1/")
            return self.reply

    app = auth_client.app
    app.state.agent_tasks = broker = Broker()

    def cap(agent_ok: bool = True) -> bytes:
        return asyncio.run(preview._capture(app, 7, False, agent_ok, "", "http://x:1/"))

    assert cap() == JPEG
    with pytest.raises(preview.PreviewError, match="zu alt"):
        cap(False)
    for reply, text in ((None, "antwortet nicht"), ({"ok": False, "error": "kaputt"}, "kaputt")):
        broker.reply = reply
        with pytest.raises(preview.PreviewError, match=text):
            cap()
