"""Host-Anmeldung mit Passkey/Hardware-Token pro Person (#42)."""

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from tesseract import hostauth, totp
from tesseract.db.models import AuditEntry
from tests.test_admin_auth import RP_ID, Authenticator

ORIGIN = {"Origin": "https://tesseract.example.org"}
PASSWORD = "geheim-genug"
HOST = {
    "domain": "nas.example.org",
    "node_id": 1,
    "upstream_host": "10.0.0.9",
    "upstream_port": 5000,
}


@pytest.fixture
def ben(auth_client: TestClient) -> dict:
    r = auth_client.post("/api/persons", json={"name": "Ben"})
    assert r.status_code == 201, r.text
    return r.json()


def _token(c: TestClient, person_id: int) -> str:
    return c.post(f"/api/persons/{person_id}/setup-link", json={}).json()["url"].rsplit("/", 1)[1]


def _register(c: TestClient, token: str, a: Authenticator, name: str, hardware: bool = False):
    opts = c.post(
        f"/api/account/{token}/passkeys/options", json={"hardware": hardware}, headers=ORIGIN
    ).json()
    assert opts["options"]["rp"]["id"] == RP_ID
    if hardware:
        sel = opts["options"]["authenticatorSelection"]
        assert sel["authenticatorAttachment"] == "cross-platform"
    return c.post(
        f"/api/account/{token}/passkeys",
        json={"id": opts["id"], "credential": a.create(opts["options"]), "name": name},
        headers=ORIGIN,
    )


def _host(c: TestClient, person_id: int, **kw) -> int:
    body = {**HOST, "login": True, "grant_person_ids": [person_id], **kw}
    r = c.post("/api/hosts", json=body)
    assert r.status_code == 201, r.text
    return r.json()["host"]["id"]


def _state(c: TestClient, hid: int) -> str:
    r = c.get(
        f"/api/hostauth/{hid}/verify",
        headers={"Accept": "text/html", "X-Tesseract-Auth-Host": HOST["domain"]},
        follow_redirects=False,
    )
    return parse_qs(urlsplit(r.headers["location"]).query)["s"][0]


def _passkey_login(c: TestClient, hid: int, a: Authenticator, **body):
    opts = c.post(f"/api/hostauth/{hid}/passkey/options", headers=ORIGIN)
    assert opts.status_code == 200, opts.text
    o = opts.json()
    return c.post(
        f"/api/hostauth/{hid}/login",
        json={
            "state": _state(c, hid),
            "passkey": {"id": o["id"], "credential": a.get(o["options"])},
            **body,
        },
        headers=ORIGIN,
    )


def test_register_list_delete(auth_client: TestClient, ben: dict) -> None:
    token = _token(auth_client, ben["id"])
    yubi = Authenticator(cred_id=b"\x07" * 32)
    phone = Authenticator(synced=True, cred_id=b"\x08" * 32)
    assert _register(auth_client, token, yubi, "YubiKey", hardware=True).status_code == 201
    r = _register(auth_client, token, phone, "iPhone")
    assert r.status_code == 201 and r.json()["device_type"] == "multi_device"
    # derselbe Schlüssel nicht zweimal
    assert _register(auth_client, token, yubi, "nochmal").status_code == 400
    keys = auth_client.get(f"/api/account/{token}").json()["passkeys"]
    assert [(k["name"], k["device_type"]) for k in keys] == [
        ("YubiKey", "single_device"),
        ("iPhone", "multi_device"),
    ]
    person = auth_client.get(f"/api/persons/{ben['id']}").json()
    assert len(person["passkeys"]) == 2
    # Admin entfernt den verlorenen Token
    r = auth_client.delete(f"/api/persons/{ben['id']}/passkeys/{keys[1]['id']}")
    assert r.status_code == 204
    # die Person selbst über den Link
    r = auth_client.delete(f"/api/account/{token}/passkeys/{keys[0]['id']}", headers=ORIGIN)
    assert r.status_code == 204
    assert auth_client.get(f"/api/account/{token}").json()["passkeys"] == []
    with auth_client.app.state.db.sessionmaker() as db:
        actions = [e.action for e in db.scalars(select(AuditEntry))]
    assert actions.count("person_passkey_added") == 2
    assert actions.count("person_passkey_removed") == 2


def test_passwordless_and_second_factor(auth_client: TestClient, ben: dict) -> None:
    token = _token(auth_client, ben["id"])
    yubi = Authenticator(cred_id=b"\x09" * 32)
    _register(auth_client, token, yubi, "YubiKey")
    # passwortlos (nur Passkey)
    hid = _host(auth_client, ben["id"], login_password_required=False, login_factor="passkey")
    info = auth_client.get(f"/api/hostauth/{hid}/info").json()
    assert info["passkey"] is True and info["totp"] is False and info["password"] is False
    r = _passkey_login(auth_client, hid, yubi)
    assert r.status_code == 200, r.text
    q = parse_qs(urlsplit(r.json()["redirect"]).query)
    with auth_client.app.state.db.sessionmaker() as db:
        rec = db.get(hostauth.HostLoginCode, hostauth.token_hash(q["code"][0]))
        assert rec.method == "passkey_hw" and rec.person_id == ben["id"]
    # als zweiter Faktor: ohne Passwort abgelehnt, mit Passwort ok
    auth_client.cookies.delete(hostauth.PERSON_COOKIE)
    hid2 = _host(
        auth_client,
        ben["id"],
        domain="b.example.org",
        login_factor="passkey",
        login_password=PASSWORD,
    )
    assert _passkey_login(auth_client, hid2, yubi, password="falsch-falsch").status_code == 401
    r = _passkey_login(auth_client, hid2, yubi, password=PASSWORD)
    assert r.status_code == 200, r.text


def test_hardware_only_rejects_synced(auth_client: TestClient, ben: dict) -> None:
    token = _token(auth_client, ben["id"])
    phone = Authenticator(synced=True, cred_id=b"\x0a" * 32)
    yubi = Authenticator(cred_id=b"\x0b" * 32)
    _register(auth_client, token, phone, "iPhone")
    _register(auth_client, token, yubi, "YubiKey")
    hid = _host(
        auth_client,
        ben["id"],
        login_password_required=False,
        login_factor="passkey",
        login_passkey_hardware=True,
    )
    assert auth_client.get(f"/api/hostauth/{hid}/info").json()["hardware_only"] is True
    assert _passkey_login(auth_client, hid, phone).status_code == 401
    assert _passkey_login(auth_client, hid, yubi).status_code == 200


def test_not_granted_and_unknown(auth_client: TestClient, ben: dict) -> None:
    token = _token(auth_client, ben["id"])
    yubi = Authenticator(cred_id=b"\x0c" * 32)
    _register(auth_client, token, yubi, "YubiKey")
    r = auth_client.post("/api/persons", json={"name": "Clara"})
    hid = _host(auth_client, r.json()["id"], login_password_required=False, login_factor="passkey")
    # Ben ist nicht freigegeben
    assert _passkey_login(auth_client, hid, yubi).status_code == 401
    # unbekannter Schlüssel
    assert _passkey_login(auth_client, hid, Authenticator(cred_id=b"\x0d" * 32)).status_code == 401
    # Host ohne Passkey: keine Challenge
    hid2 = _host(auth_client, r.json()["id"], domain="c.example.org", login_password=PASSWORD)
    assert (
        auth_client.post(f"/api/hostauth/{hid2}/passkey/options", headers=ORIGIN).status_code == 409
    )


def test_any_factor_and_remembered(auth_client: TestClient, ben: dict) -> None:
    """„TOTP oder Passkey“: beides geht; ein Passkey zählt danach auch für Hosts mit Passkey."""
    token = _token(auth_client, ben["id"])
    yubi = Authenticator(cred_id=b"\x0e" * 32)
    _register(auth_client, token, yubi, "YubiKey")
    start = auth_client.post(f"/api/account/{token}/totp/start", json={}, headers=ORIGIN).json()
    code = totp.code_at(start["secret"], totp.current_step())
    auth_client.post(f"/api/account/{token}/totp/confirm", json={"code": code}, headers=ORIGIN)
    a = _host(auth_client, ben["id"], login_password_required=False, login_factor="any")
    b = _host(
        auth_client,
        ben["id"],
        domain="b.example.org",
        login_password_required=False,
        login_factor="passkey",
    )
    info = auth_client.get(f"/api/hostauth/{a}/info").json()
    assert info["totp"] is True and info["passkey"] is True
    assert _passkey_login(auth_client, a, yubi).status_code == 200
    assert auth_client.get(f"/api/hostauth/{b}/info").json()["remembered"] == "Ben"
    # TOTP-Host: Passkey-Anmeldung auf diesem Gerät reicht nicht
    c = _host(
        auth_client,
        ben["id"],
        domain="c.example.org",
        login_password_required=False,
        login_factor="totp",
    )
    assert auth_client.get(f"/api/hostauth/{c}/info").json()["remembered"] is None
