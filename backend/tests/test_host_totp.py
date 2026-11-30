"""Host-Anmeldung mit TOTP pro Person (#41): Einrichten, Login, Wiederverwendung, Bremse."""

import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from tesseract import hostauth, totp
from tesseract.caddy.config import HostSpec, NodeSpec, build_config
from tesseract.db.models import AuditEntry, Person

ORIGIN = {"Origin": "https://tesseract.example.org"}
PASSWORD = "geheim-genug"
HOST = {
    "domain": "wiki.example.org",
    "node_id": 1,
    "upstream_host": "10.0.0.5",
    "upstream_port": 80,
}


# ---------- RFC 6238 ----------


def test_rfc6238_vector() -> None:
    # Testvektor aus RFC 6238 (SHA-1, Geheimnis "12345678901234567890"), 8 → 6 Stellen
    import base64

    secret = base64.b32encode(b"12345678901234567890").decode()
    assert totp.code_at(secret, 59 // 30) == "287082"
    assert totp.code_at(secret, 1111111109 // 30) == "081804"


def test_verify_window_and_replay() -> None:
    secret = totp.new_secret()
    now = time.time()
    step = totp.current_step(now)
    code = totp.code_at(secret, step)
    assert totp.verify(secret, code, None, now) == step
    assert totp.verify(secret, code, step, now) is None  # schon benutzt
    assert totp.verify(secret, totp.code_at(secret, step - 1), None, now) == step - 1
    assert totp.verify(secret, totp.code_at(secret, step - 3), None, now) is None
    assert totp.verify(secret, "12345", None, now) is None
    assert totp.uri(secret, "Anna B").startswith("otpauth://totp/Tesseract%3AAnna%20B?secret=")


def test_recovery_codes() -> None:
    codes = totp.new_recovery_codes()
    hashes = [totp.recovery_hash(c) for c in codes]
    assert len(set(codes)) == 10
    rest = totp.use_recovery(hashes, codes[3].upper().replace("-", " "))
    assert rest is not None and len(rest) == 9
    assert totp.use_recovery(rest, codes[3]) is None


def test_caddy_passes_person_headers() -> None:
    host = HostSpec(5, "a.example.org", "http", "10.0.0.1", 80, login=True)
    cfg = build_config(NodeSpec(admin_listen="x", hosts=[host], hostauth_url="http://t:8000"))
    chain = cfg["apps"]["http"]["servers"]["https"]["routes"][0]["handle"][0]["routes"]
    ok = chain[1]["handle"][0]["handle_response"][0]["routes"]
    assert ok[1]["handle"][0]["request"] == {"delete": ["Remote-User"]}
    assert ok[2]["handle"][0]["request"]["set"]["Remote-User"] == [
        "{http.reverse_proxy.header.X-Tesseract-User}"
    ]


# ---------- Ablauf ----------


@pytest.fixture
def anna(auth_client: TestClient) -> dict:
    r = auth_client.post("/api/persons", json={"name": "Anna"})
    assert r.status_code == 201, r.text
    with auth_client.app.state.db.sessionmaker() as db:
        db.get(Person, r.json()["id"]).email = "anna@example.org"  # sonst aus LDAP
        db.commit()
    return r.json()


def _setup_totp(c: TestClient, person_id: int) -> tuple[str, str, list[str]]:
    """Einrichtungslink → QR → bestätigen. Gibt (Token, Geheimnis, Wiederherstellungscodes)."""
    assert c.post(f"/api/persons/{person_id}/setup-link").status_code == 422  # ohne JSON
    r = c.post(f"/api/persons/{person_id}/setup-link", json={})
    assert r.status_code == 200, r.text
    link = r.json()
    assert "/a/" in link["url"] and link["qr_svg"].startswith("<svg")
    token = link["url"].rsplit("/", 1)[1]
    info = c.get(f"/api/account/{token}").json()
    assert info["person"] == "Anna" and info["totp"] is False
    assert c.post(f"/api/account/{token}/totp/start", json={}).status_code == 403  # Origin
    start = c.post(f"/api/account/{token}/totp/start", json={}, headers=ORIGIN).json()
    secret = start["secret"]
    assert start["uri"].startswith("otpauth://totp/")
    r = c.post(f"/api/account/{token}/totp/confirm", json={"code": "000000"}, headers=ORIGIN)
    assert r.status_code == 400
    code = totp.code_at(secret, totp.current_step())
    r = c.post(f"/api/account/{token}/totp/confirm", json={"code": code}, headers=ORIGIN)
    assert r.status_code == 200, r.text
    return token, secret, r.json()["recovery_codes"]


def _host(c: TestClient, **kw) -> int:
    r = c.post("/api/hosts", json={**HOST, "login": True, **kw})
    assert r.status_code == 201, r.text
    return r.json()["host"]["id"]


def _state(c: TestClient, hid: int) -> str:
    r = c.get(
        f"/api/hostauth/{hid}/verify",
        headers={"Accept": "text/html", "X-Tesseract-Auth-Host": HOST["domain"]},
        follow_redirects=False,
    )
    return parse_qs(urlsplit(r.headers["location"]).query)["s"][0]


def _login(c: TestClient, hid: int, **body):
    return c.post(
        f"/api/hostauth/{hid}/login",
        json={"state": _state(c, hid), **body},
        headers=ORIGIN,
    )


def _cookie(c: TestClient, hid: int, r) -> str:
    q = parse_qs(urlsplit(r.json()["redirect"]).query)
    state = c.cookies.get(hostauth.STATE_COOKIE) or ""
    cb = c.get(
        f"/api/hostauth/{hid}/callback?code={q['code'][0]}",
        headers={"Cookie": f"{hostauth.STATE_COOKIE}={state}"},
        follow_redirects=False,
    )
    del state
    session = next(x for x in cb.headers.get_list("set-cookie") if x.startswith(hostauth.COOKIE))
    return session.split(";")[0]


def test_setup_and_reset(auth_client: TestClient, anna: dict) -> None:
    token, _, codes = _setup_totp(auth_client, anna["id"])
    assert len(codes) == 10
    p = auth_client.get(f"/api/persons/{anna['id']}").json()
    assert p["totp"] is True and p["recovery_left"] == 10 and p["setup_link_expires_at"]
    with auth_client.app.state.db.sessionmaker() as db:
        person = db.get(Person, anna["id"])
        # Geheimnis nur verschlüsselt
        assert person.totp_secret_enc and len(person.totp_secret_enc) > 40
    # neuer Link → alter gilt nicht mehr
    auth_client.post(f"/api/persons/{anna['id']}/setup-link", json={})
    assert auth_client.get(f"/api/account/{token}").status_code == 404
    assert auth_client.delete(f"/api/persons/{anna['id']}/totp").status_code == 204
    assert auth_client.get(f"/api/persons/{anna['id']}").json()["totp"] is False
    with auth_client.app.state.db.sessionmaker() as db:
        actions = {e.action for e in db.scalars(select(AuditEntry))}
    assert {"person_setup_link", "person_totp_enabled", "person_totp_reset"} <= actions


def test_password_and_totp(auth_client: TestClient, anna: dict) -> None:
    _, secret, codes = _setup_totp(auth_client, anna["id"])
    # nur TOTP ohne Freigabe: niemand darf
    hid = _host(auth_client, login_password_required=False, login_factor="totp")
    step = totp.current_step() + 1  # der aktuelle Schritt ging schon beim Einrichten drauf
    r = _login(auth_client, hid, username="anna", code=totp.code_at(secret, step))
    assert r.status_code == 401
    # Person freigeben, Passwort + TOTP
    r = auth_client.put(
        f"/api/hosts/{hid}",
        json={
            **HOST,
            "login": True,
            "login_factor": "totp",
            "login_password": PASSWORD,
            "grant_person_ids": [anna["id"]],
        },
    )
    assert r.status_code == 200, r.text
    info = auth_client.get(f"/api/hostauth/{hid}/info").json()
    assert info["password"] is True and info["factor"] == "totp"
    # falsches Passwort, richtiger Code → abgelehnt
    good = totp.code_at(secret, step)
    assert _login(auth_client, hid, password="x" * 9, username="Anna", code=good).status_code == 401
    r = _login(auth_client, hid, password=PASSWORD, username="ANNA@example.org", code=good)
    assert r.status_code == 200, r.text
    jar = _cookie(auth_client, hid, r)
    v = auth_client.get(f"/api/hostauth/{hid}/verify", headers={"Cookie": jar})
    assert v.status_code == 204 and v.headers["x-tesseract-user"] == "Anna"
    assert v.headers["x-tesseract-email"] == "anna@example.org"
    # derselbe Code ein zweites Mal: abgelehnt (andere Sitzung, kein Merken)
    auth_client.cookies.delete(hostauth.PERSON_COOKIE)
    r = _login(auth_client, hid, password=PASSWORD, username="Anna", code=good)
    assert r.status_code == 401
    # Wiederherstellungscode: genau einmal
    r = _login(auth_client, hid, password=PASSWORD, username="Anna", code=codes[0])
    assert r.status_code == 200
    auth_client.cookies.delete(hostauth.PERSON_COOKIE)
    r = _login(auth_client, hid, password=PASSWORD, username="Anna", code=codes[0])
    assert r.status_code == 401
    assert auth_client.get(f"/api/persons/{anna['id']}").json()["recovery_left"] == 9
    # Person gesperrt → Anmeldung gilt nicht mehr
    auth_client.put(f"/api/persons/{anna['id']}", json={"name": "Anna", "disabled": True})
    assert (
        auth_client.get(f"/api/hostauth/{hid}/verify", headers={"Cookie": jar}).status_code != 204
    )


def test_remembered_person_and_mode_change(auth_client: TestClient, anna: dict) -> None:
    _, secret, _ = _setup_totp(auth_client, anna["id"])
    grants = {"grant_person_ids": [anna["id"]]}
    a = _host(auth_client, login_password_required=False, login_factor="totp", **grants)
    b = _host(
        auth_client,
        domain="b.example.org",
        login_password_required=False,
        login_factor="totp",
        **grants,
    )
    code = totp.code_at(secret, totp.current_step() + 1)
    r = _login(auth_client, a, username="Anna", code=code, remember=True)
    assert r.status_code == 200
    person_cookie = next(
        x for x in r.headers.get_list("set-cookie") if x.startswith(hostauth.PERSON_COOKIE)
    )
    assert "max-age=2592000" in person_cookie.lower() and "samesite=strict" in person_cookie.lower()
    jar = _cookie(auth_client, a, r)
    # anderer Host: ohne Code, die Person ist auf diesem Gerät bekannt
    assert auth_client.get(f"/api/hostauth/{b}/info").json()["remembered"] == "Anna"
    r = _login(auth_client, b)
    assert r.status_code == 200, r.text
    # Host verlangt jetzt zusätzlich ein Passwort → alte Anmeldung reicht nicht mehr
    auth_client.put(
        f"/api/hosts/{a}",
        json={**HOST, "login": True, "login_factor": "totp", "login_password": PASSWORD, **grants},
    )
    assert auth_client.get(f"/api/hostauth/{a}/verify", headers={"Cookie": jar}).status_code != 204
    # abmelden auf der Anmeldeseite
    assert auth_client.post("/api/hostauth/person/logout", headers=ORIGIN).status_code == 204
    assert auth_client.get(f"/api/hostauth/{b}/info").json()["remembered"] is None


def test_person_throttle(auth_client: TestClient, anna: dict) -> None:
    _setup_totp(auth_client, anna["id"])
    grants = {"grant_person_ids": [anna["id"]]}
    hid = _host(auth_client, login_password_required=False, login_factor="totp", **grants)
    # über viele IPs verteilt: nach 10 Fehlversuchen ist die Person gebremst
    for i in range(10):
        c = TestClient(auth_client.app, client=(f"198.51.100.{i}", 1000))
        assert _login(c, hid, username="Anna", code="000000").status_code == 401
    c = TestClient(auth_client.app, client=("198.51.100.99", 1000))
    assert _login(c, hid, username="Anna", code="000000").status_code == 429


def test_mode_validation(auth_client: TestClient) -> None:
    r = auth_client.post(
        "/api/hosts", json={**HOST, "login": True, "login_password_required": False}
    )
    assert r.status_code == 422
