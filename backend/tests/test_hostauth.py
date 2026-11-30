"""Host-Anmeldung durch Tesseract (#40): Caddy-Config, Anmeldung, Cookies, CSRF, Bremse."""

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from tesseract import hostauth
from tesseract.caddy.config import AreaSpec, HostSpec, NodeSpec, build_config
from tesseract.db.models import AuditEntry, Ban, Host
from tests.conftest import FakeCaddy

HOST = {
    "domain": "fotos.example.org",
    "node_id": 1,
    "upstream_host": "10.0.0.5",
    "upstream_port": 2342,
}
ORIGIN = {"Origin": "https://tesseract.example.org"}
PASSWORD = "geheim-genug"


def _routes(cfg: dict, server: str = "https") -> list[dict]:
    return cfg["apps"]["http"]["servers"][server]["routes"]


def _chain(cfg: dict) -> list[dict]:
    return _routes(cfg)[0]["handle"][0]["routes"]


# ---------- Caddy-Config ----------


def test_config_chain_and_callback() -> None:
    host = HostSpec(7, "a.example.org", "http", "10.0.0.1", 80, waf_mode="block", login=True)
    cfg = build_config(
        NodeSpec(admin_listen="x", hosts=[host], hostauth_url="http://tesseract:8000")
    )
    chain = _chain(cfg)
    assert chain[0]["handle"][0]["handler"] == "waf"
    own, check = chain[1], chain[2]["handle"][0]
    assert own["match"][0]["path"] == ["/.tesseract/auth/callback", "/.tesseract/auth/logout"]
    assert own["terminal"] is True
    assert own["handle"][0]["upstreams"] == [{"dial": "tesseract:8000"}]
    assert own["handle"][0]["rewrite"]["uri"].startswith("/api/hostauth/7/")
    assert check["rewrite"] == {"method": "GET", "uri": "/api/hostauth/7/verify"}
    sets = check["headers"]["request"]["set"]
    assert sets["X-Tesseract-Auth-Host"] == ["{http.request.host}"]
    assert "Host" not in sets  # lokal: direkt zum Controller
    # 2xx → weiter, sonst Antwort samt Headern (Location, State-Cookie) an den Browser
    assert check["handle_response"][0]["match"] == {"status_code": [2]}
    deny = check["handle_response"][1]["routes"][0]["handle"]
    assert [h["handler"] for h in deny] == ["copy_response_headers", "copy_response"]
    assert chain[-1]["handle"][0]["handler"] == "reverse_proxy"
    # Port 80 leitet immer auf HTTPS um (Cookie nur über HTTPS)
    http = _routes(cfg, "http")[0]
    assert http["handle"][0]["status_code"] == 308


def test_config_agent_node_and_missing_url() -> None:
    host = HostSpec(3, "a.example.org", "http", "10.0.0.1", 80, login=True)
    cfg = build_config(
        NodeSpec(
            admin_listen="x",
            hosts=[host],
            hostauth_url="https://tesseract.example.org",
            hostauth_host="tesseract.example.org",
        )
    )
    check = _chain(cfg)[1]["handle"][0]
    assert check["upstreams"] == [{"dial": "tesseract.example.org:443"}]
    assert check["headers"]["request"]["set"]["Host"] == ["tesseract.example.org"]
    assert check["transport"]["tls"] == {"server_name": "tesseract.example.org"}

    # ohne Weg zum Controller: lieber zu als offen
    cfg = build_config(NodeSpec(admin_listen="x", hosts=[host]))
    assert _chain(cfg)[0]["handle"][0]["status_code"] == 503


def test_config_area_without_login() -> None:
    host = HostSpec(
        3,
        "a.example.org",
        "http",
        "10.0.0.1",
        80,
        login=True,
        areas=(AreaSpec(paths=("/api",), login=False),),
    )
    cfg = build_config(NodeSpec(admin_listen="x", hosts=[host], hostauth_url="http://t:8000"))
    area = _chain(cfg)[0]
    assert area["match"] == [{"path": ["/api", "/api/*"]}]
    assert "hostauth" not in str(area)
    assert "/api/hostauth/3/verify" in str(_chain(cfg)[1:])


def test_config_with_mtls_and_internal() -> None:
    host = HostSpec(
        4,
        "a.example.org",
        "http",
        "10.0.0.1",
        80,
        access="mtls",
        allowed=(("ab" * 32, "PEM"),),
        internal=True,
        login=True,
    )
    cfg = build_config(
        NodeSpec(
            admin_listen="x",
            hosts=[host],
            hostauth_url="http://t:8000",
            internal_networks=("192.168.0.0/16",),
        )
    )
    handlers = [r["handle"][0].get("handler") for r in _chain(cfg)]
    # nur intern → Zertifikat → Rückweg der Anmeldung → Anmeldung → Dienst
    assert handlers == ["static_response", "static_response", "reverse_proxy"] + [
        "reverse_proxy",
        "reverse_proxy",
    ]
    assert _chain(cfg)[0]["handle"][0]["abort"] is True


# ---------- Hilfsfunktionen ----------


@pytest.mark.parametrize(
    ("rd", "expected"),
    [
        ("/fotos?x=1", "/fotos?x=1"),
        ("//evil.example", "/"),
        ("/\\evil.example", "/"),
        ("https://evil.example", "/"),
        ("", "/"),
        ("/a\nb", "/"),
    ],
)
def test_safe_rd(rd: str, expected: str) -> None:
    assert hostauth.safe_rd(rd) == expected


def test_host_matches() -> None:
    assert hostauth.host_matches("a.example.org", "A.example.org:443")
    assert not hostauth.host_matches("a.example.org", "evil.org")
    assert hostauth.host_matches("*.example.org", "x.example.org")
    assert not hostauth.host_matches("*.example.org", "x.y.example.org")
    assert not hostauth.host_matches("*.example.org", "example.org")
    assert hostauth.throttle_key("2001:db8::1", 1) == hostauth.throttle_key("2001:db8::ff", 1)


# ---------- Ablauf über die API ----------


def _create(c: TestClient, **extra) -> dict:
    r = c.post("/api/hosts", json={**HOST, **extra})
    assert r.status_code == 201, r.text
    return r.json()["host"]


def _verify(c: TestClient, host_id: int, cookie: str = "", accept: str = "text/html"):
    headers = {
        "Accept": accept,
        "X-Tesseract-Auth-Host": HOST["domain"],
        "X-Tesseract-Auth-Uri": "/album/1?x=2",
        "X-Tesseract-Auth-Method": "GET",
    }
    if cookie:
        headers["Cookie"] = cookie
    return c.get(f"/api/hostauth/{host_id}/verify", headers=headers, follow_redirects=False)


def _state(c: TestClient, host_id: int) -> str:
    r = _verify(c, host_id)
    assert r.status_code == 302
    return parse_qs(urlsplit(r.headers["location"]).query)["s"][0]


def _login(c: TestClient, host_id: int, state: str, password: str = PASSWORD, **kw):
    body = {"password": password, "state": state, "rd": "/album/1?x=2", **kw}
    return c.post(f"/api/hostauth/{host_id}/login", json=body, headers=ORIGIN)


def test_password_required_and_never_returned(auth_client: TestClient) -> None:
    r = auth_client.post("/api/hosts", json={**HOST, "login": True})
    assert r.status_code == 422
    r = auth_client.post("/api/hosts", json={**HOST, "login": True, "login_password": "kurz"})
    assert r.status_code == 422
    host = _create(auth_client, login=True, login_password=PASSWORD)
    assert host["login"] is True and host["login_password_set"] is True
    assert PASSWORD not in str(host) and "argon2" not in str(host)
    versions = auth_client.get(f"/api/hosts/{host['id']}/versions").json()
    assert "argon2" not in str(versions)


def test_full_flow(auth_client: TestClient, caddy: FakeCaddy) -> None:
    host = _create(auth_client, login=True, login_password=PASSWORD)
    hid = host["id"]
    route = next(r for r in _routes(caddy.last) if r.get("@id") == f"host-{hid}")
    assert f"/api/hostauth/{hid}/verify" in str(route)

    # ohne Anmeldung: Weiterleitung zur Anmeldeseite + State-Cookie auf der Host-Domain
    r = _verify(auth_client, hid)
    assert r.status_code == 302
    loc = urlsplit(r.headers["location"])
    assert (loc.scheme, loc.netloc, loc.path) == ("https", "tesseract.example.org", f"/h/{hid}")
    q = parse_qs(loc.query)
    assert q["rd"] == ["/album/1?x=2"]
    cookie = r.headers["set-cookie"]
    assert cookie.startswith(f"{hostauth.STATE_COOKIE}={q['s'][0]}")
    for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
        assert part.lower() in cookie.lower()
    # Bilder, Skripte, APIs: 401 statt Weiterleitung
    assert _verify(auth_client, hid, accept="image/png").status_code == 401

    assert auth_client.get(f"/api/hostauth/{hid}/info").json() == {
        "domain": "fotos.example.org",
        "password": True,
        "factor": "none",
        "totp": False,
        "passkey": False,
        "hardware_only": False,
        "remembered": None,
        "person": None,
    }
    state = q["s"][0]
    r = _login(auth_client, hid, state)
    assert r.status_code == 200, r.text
    target = urlsplit(r.json()["redirect"])
    assert (target.netloc, target.path) == ("fotos.example.org", "/.tesseract/auth/callback")
    code = parse_qs(target.query)["code"][0]

    # fremder Browser (anderes State-Cookie): Code gilt nicht – und ist danach verbraucht
    cb = f"/api/hostauth/{hid}/callback?code={code}&rd=/album"
    r = auth_client.get(
        cb, headers={"Cookie": f"{hostauth.STATE_COOKIE}=anderer"}, follow_redirects=False
    )
    assert r.status_code == 400
    r = auth_client.get(
        cb, headers={"Cookie": f"{hostauth.STATE_COOKIE}={state}"}, follow_redirects=False
    )
    assert r.status_code == 400

    code = parse_qs(urlsplit(_login(auth_client, hid, state).json()["redirect"]).query)["code"][0]
    r = auth_client.get(
        f"/api/hostauth/{hid}/callback?code={code}&rd=//evil.example",
        headers={"Cookie": f"{hostauth.STATE_COOKIE}={state}"},
        follow_redirects=False,
    )
    assert r.status_code == 302 and r.headers["location"] == "/"
    set_cookie = r.headers.get_list("set-cookie")
    session = next(c for c in set_cookie if c.startswith(hostauth.COOKIE + "="))
    assert "max-age=43200" in session.lower()  # 12 h
    token = session.split(";")[0].split("=", 1)[1]
    jar = f"{hostauth.COOKIE}={token}"
    assert _verify(auth_client, hid, cookie=jar).status_code == 204
    # Cookie gilt nur für diesen Host
    other = _create(auth_client, domain="b.example.org", login=True, login_password=PASSWORD)
    assert _verify(auth_client, other["id"], cookie=jar).status_code == 302
    assert auth_client.get(f"/api/hosts/{hid}").json()["login_sessions"] == 1

    with auth_client.app.state.db.sessionmaker() as db:
        actions = [e.action for e in db.scalars(select(AuditEntry))]
    assert "host_login" in actions

    # Abmelden
    r = auth_client.get(
        f"/api/hostauth/{hid}/logout", headers={"Cookie": jar}, follow_redirects=False
    )
    assert r.status_code == 302
    assert _verify(auth_client, hid, cookie=jar).status_code == 302


def test_csrf_and_wrong_password(auth_client: TestClient) -> None:
    hid = _create(auth_client, login=True, login_password=PASSWORD)["id"]
    state = _state(auth_client, hid)
    body = {"password": PASSWORD, "state": state}
    url = f"/api/hostauth/{hid}/login"
    assert auth_client.post(url, json=body).status_code == 403  # ohne Origin
    r = auth_client.post(url, json=body, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = auth_client.post(url, json=body, headers={"Referer": "https://tesseract.example.org/h/1"})
    assert r.status_code == 200
    r = _login(auth_client, hid, state, password="falsch-falsch")
    assert r.status_code == 401
    with auth_client.app.state.db.sessionmaker() as db:
        failed = db.scalars(
            select(AuditEntry).where(AuditEntry.action == "host_login_failed")
        ).all()
    assert len(failed) == 1 and failed[0].target == "fotos.example.org"


def test_throttle_and_autoban(auth_client: TestClient) -> None:
    auth_client.put("/api/settings/general", json={"autoban_hits": 3, "autoban_exempt": []})
    hid = _create(auth_client, login=True, login_password=PASSWORD)["id"]
    state = _state(auth_client, hid)
    # echte Client-IP (sonst „testclient“ – zählt nicht für die Auto-Sperre)
    c = TestClient(auth_client.app, client=("203.0.113.7", 50000))
    codes = [_login(c, hid, state, password="falsch-falsch").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    # auch das richtige Passwort hilft während der Bremse nicht
    assert _login(c, hid, state).status_code == 429
    with auth_client.app.state.db.sessionmaker() as db:
        bans = db.scalars(select(Ban)).all()
    assert len(bans) == 1 and "Fehlanmeldungen" in bans[0].reason
    assert bans[0].host == "fotos.example.org"


def test_password_change_ends_sessions(auth_client: TestClient) -> None:
    host = _create(auth_client, login=True, login_password=PASSWORD)
    hid = host["id"]
    with auth_client.app.state.db.sessionmaker() as db:
        h = db.get(Host, hid)
        token, _ = hostauth.create_session(
            db, h, method="password", person_id=None, ip=None, user_agent=None
        )
        db.commit()
    jar = f"{hostauth.COOKIE}={token}"
    assert _verify(auth_client, hid, cookie=jar).status_code == 204
    # Speichern ohne neues Passwort: Anmeldung bleibt
    r = auth_client.put(f"/api/hosts/{hid}", json={**HOST, "login": True, "login_hours": 24})
    assert r.status_code == 200
    assert _verify(auth_client, hid, cookie=jar).status_code == 204
    r = auth_client.put(
        f"/api/hosts/{hid}", json={**HOST, "login": True, "login_password": "ganz-neu-123"}
    )
    assert r.status_code == 200
    assert r.json()["host"]["login_password_changed_at"] is not None
    assert _verify(auth_client, hid, cookie=jar).status_code == 302
    # Anmeldung aus → verify sperrt (veraltete Config auf einem Node bleibt zu)
    auth_client.put(f"/api/hosts/{hid}", json={**HOST, "login": False})
    assert _verify(auth_client, hid).status_code == 403


def test_wildcard_host_name() -> None:
    h = Host(domain="*.example.org")
    assert hostauth.target_name(h, "x.example.org") == "x.example.org"
    assert hostauth.target_name(h, "evil.org") is None
    assert hostauth.target_name(Host(domain="a.example.org"), "evil.org") == "a.example.org"


def test_agent_node_reaches_controller_domain(auth_client: TestClient) -> None:
    from tesseract.db.models import Node
    from tesseract.services import node_config

    host = _create(auth_client, login=True, login_password=PASSWORD)
    with auth_client.app.state.db.sessionmaker() as db:
        node = db.get(Node, 1)
        node.kind = "agent"
        cfg = node_config(db, node, auth_client.app.state.settings)
    route = next(r for r in _routes(cfg) if r.get("@id") == f"host-{host['id']}")
    assert "tesseract.example.org:443" in str(route)
