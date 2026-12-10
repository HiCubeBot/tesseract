"""Standorte und Warnung bei auffälligem Standortwechsel (#52)."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from tesseract import locations as loc
from tesseract.db.models import Device, Location, LocationAlert, LocationKnown, utcnow
from tesseract.services import allowed_devices, get_general
from tests.test_logs import access

BERLIN = {
    "country": "DE",
    "city": "Berlin",
    "lat": 52.52,
    "lon": 13.40,
    "asn": 3320,
    "as_org": "Deutsche Telekom AG",
}
MUNICH = {**BERLIN, "city": "München", "lat": 48.14, "lon": 11.58}
NEW_YORK = {
    "country": "US",
    "city": "New York",
    "lat": 40.71,
    "lon": -74.0,
    "asn": 7922,
    "as_org": "Comcast Cable",
}
AWS = {
    "country": "DE",
    "city": "Frankfurt",
    "lat": 50.11,
    "lon": 8.68,
    "asn": 16509,
    "as_org": "Amazon.com, Inc.",
}


def _person_device(c: TestClient, name: str = "Anna") -> tuple[int, int]:
    # CA einmal je Test einrichten (zweiter Aufruf: schon eingerichtet)
    c.post("/api/ca/setup", json={"passphrase": "root-passphrase-123"})
    p = c.post("/api/persons", json={"name": name}).json()
    r = c.post(f"/api/persons/{p['id']}/devices", json={"name": "Laptop"})
    assert r.status_code == 201, r.text
    d = r.json()["device"]
    return p["id"], d["id"]


def _tracker(db, **rules):
    g = get_general(db)
    g = {**g, "location_rules": {**g["location_rules"], **rules}}
    return loc.tracker(db, g)


def test_km_and_classification() -> None:
    assert 500 < loc.km(52.52, 13.40, 48.14, 11.58) < 510  # Berlin – München
    assert 6300 < loc.km(52.52, 13.40, 40.71, -74.0) < 6450  # Berlin – New York
    assert loc.tolerant("Vodafone GmbH") and loc.tolerant("Mullvad VPN AB")
    assert loc.datacenter("Amazon.com, Inc.") and loc.datacenter("Hetzner Online GmbH")
    assert not loc.datacenter("Deutsche Telekom AG")


def test_travel_country_and_dedupe(auth_client: TestClient) -> None:
    pid, did = _person_device(auth_client)
    t0 = utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=5)
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        tr = _tracker(db)
        # erster Ort ist nie auffällig, gleiche IP in derselben Stunde wird verdichtet
        tr.observe(ts=t0, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(
            ts=t0 + timedelta(minutes=5), ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev
        )
        # Berlin → München in 4 Stunden: ~500 km, 125 km/h – unauffällig
        tr.observe(
            ts=t0 + timedelta(hours=4), ip="84.150.0.2", where=MUNICH, person_id=pid, device=dev
        )
        assert tr.alerts == []
        # München → New York 30 Minuten später: unmöglich, dazu ein neues Land
        tr.observe(
            ts=t0 + timedelta(hours=4, minutes=30),
            ip="24.90.0.7",
            where=NEW_YORK,
            person_id=pid,
            device=dev,
        )
        kinds = sorted(a.kind for a in tr.alerts)
        assert kinds == ["asn", "country", "travel"]
        travel = next(a for a in tr.alerts if a.kind == "travel")
        assert travel.details["kmh"] > 900 and travel.details["from"]["city"] == "München"
        db.commit()
        rows = list(db.scalars(select(Location).where(Location.person_id == pid)))
        assert len(rows) == 3 and sum(r.count for r in rows) == 4
        # dieselbe IP eine Stunde später: keine neue Warnung (einmal je Tag)
        tr2 = _tracker(db)
        tr2.observe(
            ts=t0 + timedelta(hours=5, minutes=10),
            ip="24.90.0.7",
            where=NEW_YORK,
            person_id=pid,
            device=dev,
        )
        assert tr2.alerts == []
        db.commit()
    # Audit-Log: „nur anzeigen“ = location_alert
    audit = auth_client.get("/api/audit", params={"action": "location_alert"}).json()
    items = audit["items"] if isinstance(audit, dict) else audit
    assert any(e["action"] == "location_alert" for e in items)


def test_concurrent_and_tolerance(auth_client: TestClient) -> None:
    pid, did = _person_device(auth_client)
    t0 = utcnow() - timedelta(hours=2)
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        tr = _tracker(db)
        tr.observe(ts=t0, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(
            ts=t0 + timedelta(minutes=5),
            ip="24.90.0.7",
            where=NEW_YORK,
            person_id=pid,
            device=dev,
        )
        assert "concurrent" in {a.kind for a in tr.alerts}
        db.rollback()

    # Mobilfunk/VPN: doppelte Toleranz – 500 km in 20 Minuten (1500 km/h) noch unauffällig
    pid, did = _person_device(auth_client, "Ben")
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        tr = _tracker(db)
        vpn = {**MUNICH, "asn": 9009, "as_org": "M247 Mullvad VPN"}
        tr.observe(ts=t0, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(
            ts=t0 + timedelta(minutes=40), ip="185.65.1.1", where=vpn, person_id=pid, device=dev
        )
        assert [a.kind for a in tr.alerts if a.kind in ("travel", "concurrent")] == []


def test_named_net_and_private_ip_skip(auth_client: TestClient) -> None:
    import ipaddress

    pid, did = _person_device(auth_client)
    t0 = utcnow() - timedelta(hours=1)
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        g = get_general(db)
        tr = loc.tracker(db, g, [("VPN", [ipaddress.ip_network("24.90.0.0/24")])])
        tr.observe(ts=t0, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(
            ts=t0 + timedelta(minutes=1), ip="24.90.0.7", where=NEW_YORK, person_id=pid, device=dev
        )
        tr.observe(ts=t0 + timedelta(minutes=2), ip="10.0.0.5", where={}, person_id=pid, device=dev)
        assert tr.alerts == []
        assert db.scalar(select(Location.net).where(Location.ip == "24.90.0.7")) == "VPN"


def test_datacenter_known_and_off(auth_client: TestClient) -> None:
    pid, did = _person_device(auth_client)
    t0 = utcnow() - timedelta(hours=3)
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        tr = _tracker(db, travel="off")
        tr.observe(ts=t0, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(ts=t0 + timedelta(hours=2), ip="3.120.0.1", where=AWS, person_id=pid, device=dev)
        assert [a.kind for a in tr.alerts] == ["datacenter"]
        db.commit()
        alert_id = tr.alerts[0].id

    # „Bekannt“ für 7 Tage: Netzbetreiber gilt als normal, kein neuer Fund
    r = auth_client.post(f"/api/locations/alerts/{alert_id}/known", json={"days": 7})
    assert r.status_code == 200 and r.json()["status"] == "known"
    with auth_client.app.state.db.sessionmaker() as db:
        k = db.scalar(select(LocationKnown).where(LocationKnown.person_id == pid))
        assert k.kind == "asn" and k.value == "16509"
        dev = db.get(Device, did)
        tr = _tracker(db)
        tr.observe(ts=utcnow(), ip="3.120.0.99", where=AWS, person_id=pid, device=dev)
        assert tr.alerts == []


def test_suspend_blocks_device_and_api(auth_client: TestClient, monkeypatch) -> None:
    pid, did = _person_device(auth_client)
    t0 = utcnow() - timedelta(hours=2)
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        tr = _tracker(db, country="suspend")
        tr.observe(ts=t0, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(
            ts=t0 + timedelta(hours=1), ip="24.90.0.7", where=NEW_YORK, person_id=pid, device=dev
        )
        assert tr.suspended and dev.suspended_at is not None
        assert "Neues Land" in dev.suspend_reason
        db.commit()
        actions = {a.action for a in tr.alerts}
        assert "suspend" in actions

    # Caddy lässt das Gerät nicht mehr durch
    with auth_client.app.state.db.sessionmaker() as db:
        from tesseract import services
        from tesseract.db.models import Person

        person = db.get(Person, pid)
        monkeypatch.setattr(services, "granted_persons", lambda _db, _h: [person])
        assert did not in [d.id for d in allowed_devices(db, None)]

    people = auth_client.get(f"/api/persons/{pid}").json()
    assert people["devices"][0]["suspended_at"] is not None
    alerts = auth_client.get("/api/locations/alerts").json()
    assert any(a["device_suspended"] for a in alerts)
    r = auth_client.post(f"/api/devices/{did}/unsuspend")
    assert r.status_code == 200 and r.json()["suspended_at"] is None
    assert auth_client.get("/api/locations/alerts").json() == [] or all(
        a["device_id"] != did for a in auth_client.get("/api/locations/alerts").json()
    )
    r = auth_client.post(f"/api/devices/{did}/suspend", json={"reason": "Test"})
    assert r.json()["suspend_reason"] == "Test"


def test_ingest_collects_locations(auth_client: TestClient) -> None:
    pid, did = _person_device(auth_client)
    app = auth_client.app
    with app.state.db.sessionmaker() as db:
        serial = db.get(Device, did).serial
    app.state.logs.geo.lookup = lambda ip: dict(BERLIN)
    line = access(tls={"client_serial": str(int(serial, 16))}, ip="84.150.0.9")
    with app.state.db.sessionmaker() as db:
        app.state.logs.local(db, [line, line], [])
        db.commit()
    data = auth_client.get(f"/api/persons/{pid}/locations", params={"days": 3650}).json()
    assert data["enabled"] is True
    assert data["places"][0]["city"] == "Berlin" and data["places"][0]["count"] == 2
    assert data["history"][0]["device"] == "Laptop"

    # Abschalten löscht alles und erfasst nichts mehr
    s = auth_client.get("/api/locations/settings").json()
    r = auth_client.put("/api/locations/settings", json={**s, "enabled": False})
    assert r.status_code == 200 and r.json()["enabled"] is False
    with app.state.db.sessionmaker() as db:
        app.state.logs.local(db, [line], [])
        db.commit()
        assert db.scalar(select(func.count()).select_from(Location)) == 0


def test_prune(auth_client: TestClient) -> None:
    pid, did = _person_device(auth_client)
    old = utcnow() - timedelta(days=40)
    with auth_client.app.state.db.sessionmaker() as db:
        dev = db.get(Device, did)
        tr = _tracker(db)
        tr.observe(ts=old, ip="84.150.0.1", where=BERLIN, person_id=pid, device=dev)
        tr.observe(ts=utcnow(), ip="84.150.0.2", where=BERLIN, person_id=pid, device=dev)
        db.add(
            LocationAlert(
                created_at=old, person_id=pid, kind="country", action="show", ip="1.2.3.4"
            )
        )
        db.commit()
        assert loc.prune(db, 14) == 1
        db.commit()
        assert db.scalar(select(func.count()).select_from(Location)) == 1
        assert db.scalar(select(func.count()).select_from(LocationAlert)) == 0


def test_host_login_records_location(auth_client: TestClient) -> None:
    from tesseract import totp
    from tesseract.db.models import Person
    from tests.test_host_totp import HOST, PASSWORD, _host, _login, _setup_totp

    p = auth_client.post("/api/persons", json={"name": "Anna"}).json()
    with auth_client.app.state.db.sessionmaker() as db:
        db.get(Person, p["id"]).email = "anna@example.org"
        db.commit()
    _, secret, _ = _setup_totp(auth_client, p["id"])
    hid = _host(
        auth_client,
        login_factor="totp",
        login_password=PASSWORD,
        grant_person_ids=[p["id"]],
    )
    assert HOST["domain"]
    auth_client.app.state.logs.geo.lookup = lambda ip: dict(BERLIN)
    code = totp.code_at(secret, totp.current_step() + 1)
    r = _login(auth_client, hid, password=PASSWORD, username="Anna", code=code)
    assert r.status_code == 200, r.text
    data = auth_client.get(f"/api/persons/{p['id']}/locations").json()
    assert data["history"][0]["source"] == "login"
    assert data["history"][0]["host"] == HOST["domain"]
    assert data["places"][0]["city"] == "Berlin"
