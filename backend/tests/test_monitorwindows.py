"""Wartungsfenster des Uptime-Monitors (#54): Zeiten, Mitternacht, Zeitumstellung, Monitor."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from tesseract import monitor
from tesseract import monitorwindows as mw
from tesseract.db.models import AuditEntry, Incident, MonitorState, UptimeDaily
from tests.test_hosts import HOST

BERLIN = ZoneInfo("Europe/Berlin")


def _at(y, mo, d, h, mi, tz=BERLIN) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=tz).astimezone(UTC)


DAILY = [{"kind": "weekly", "days": [], "start": "00:00", "end": "00:45", "note": "Backup"}]
NIGHT = [{"kind": "weekly", "days": [], "start": "23:30", "end": "01:00", "note": ""}]


def test_validate() -> None:
    w = mw.validate({"kind": "weekly", "days": [6, 0, 0], "start": "0:05", "end": "1:00"})
    assert w == {"kind": "weekly", "days": [0, 6], "start": "00:05", "end": "01:00", "note": ""}
    assert (
        mw.validate({"kind": "weekly", "days": list(range(7)), "start": "1:00", "end": "2:00"})[
            "days"
        ]
        == []
    )
    once = mw.validate({"kind": "once", "start": "2026-12-12T08:00", "end": "2026-12-12T12:00"})
    assert once["start"] == "2026-12-12T08:00"
    for bad in (
        {"kind": "weekly", "start": "25:00", "end": "01:00"},
        {"kind": "weekly", "start": "01:00", "end": "01:00"},
        {"kind": "weekly", "days": [7], "start": "01:00", "end": "02:00"},
        {"kind": "once", "start": "2026-12-12T08:00", "end": "2026-12-12T07:00"},
        {"kind": "monthly", "start": "01:00", "end": "02:00"},
    ):
        with pytest.raises(ValueError):
            mw.validate(bad)


def test_daily_window() -> None:
    assert mw.active(DAILY, _at(2026, 12, 10, 0, 10), BERLIN).note == "Backup"
    assert mw.active(DAILY, _at(2026, 12, 10, 0, 45), BERLIN) is None
    assert mw.active(DAILY, _at(2026, 12, 9, 23, 59), BERLIN) is None
    span = mw.active(DAILY, _at(2026, 12, 10, 0, 0), BERLIN)
    assert span.end == _at(2026, 12, 10, 0, 45)
    # Nachfrist verlängert das Fenster
    assert mw.active(DAILY, _at(2026, 12, 10, 0, 50), BERLIN, grace=10) is not None
    assert mw.active(DAILY, _at(2026, 12, 10, 0, 56), BERLIN, grace=10) is None


def test_over_midnight_and_weekdays() -> None:
    assert mw.active(NIGHT, _at(2026, 12, 10, 23, 45), BERLIN) is not None
    span = mw.active(NIGHT, _at(2026, 12, 11, 0, 30), BERLIN)
    assert span is not None and span.end == _at(2026, 12, 11, 1, 0)
    assert mw.active(NIGHT, _at(2026, 12, 11, 1, 0), BERLIN) is None
    # nur sonntags (6) 23:30 – der Montagmorgen gehört noch zum Fenster des Sonntags
    sun = [{"kind": "weekly", "days": [6], "start": "23:30", "end": "01:00"}]
    assert mw.active(sun, _at(2026, 12, 14, 0, 30), BERLIN) is not None  # Mo 00:30
    assert mw.active(sun, _at(2026, 12, 15, 0, 30), BERLIN) is None  # Di 00:30
    assert mw.active(sun, _at(2026, 12, 13, 23, 40), BERLIN) is not None  # So 23:40


def test_dst_keeps_local_time() -> None:
    # Winter (UTC+1) und Sommer (UTC+2): täglich 00:00–00:45 bleibt 00:00 Ortszeit
    winter = mw.active(DAILY, _at(2026, 1, 15, 0, 20), BERLIN)
    summer = mw.active(DAILY, _at(2026, 7, 15, 0, 20), BERLIN)
    assert winter.start.hour == 23 and summer.start.hour == 22
    # Tag der Umstellung auf Sommerzeit (29.03.2026, 02:00 → 03:00)
    spring = [{"kind": "weekly", "days": [], "start": "01:30", "end": "03:30"}]
    s = mw.active(spring, datetime(2026, 3, 29, 1, 0, tzinfo=UTC), BERLIN)  # 03:00 MESZ
    assert s is not None and s.end - s.start == timedelta(hours=1)
    # Rückstellung (25.10.2026, 03:00 → 02:00): das Fenster dauert eine Stunde länger
    autumn = mw.active(spring, datetime(2026, 10, 25, 0, 0, tzinfo=UTC), BERLIN)
    assert autumn is not None and autumn.end - autumn.start == timedelta(hours=3)
    # über Mitternacht in der Nacht der Umstellung
    s = mw.active(NIGHT, datetime(2026, 10, 24, 22, 45, tzinfo=UTC), BERLIN)  # 00:45 MESZ
    assert s is not None and s.end == _at(2026, 10, 25, 1, 0)


def test_once_and_upcoming() -> None:
    once = [
        {"kind": "once", "start": "2026-12-12T08:00", "end": "2026-12-12T12:00", "note": "Update"}
    ]
    assert mw.active(once, _at(2026, 12, 12, 9, 0), BERLIN).note == "Update"
    assert mw.active(once, _at(2026, 12, 12, 12, 0), BERLIN) is None
    nxt = mw.upcoming(DAILY + once, _at(2026, 12, 11, 12, 0), BERLIN, limit=3)
    assert [x.note for x in nxt] == ["Backup", "Update", "Backup"]
    # aneinander anschließende Fenster zählen als eins
    chain = [
        {"kind": "weekly", "days": [], "start": "00:00", "end": "01:00"},
        {"kind": "weekly", "days": [], "start": "01:00", "end": "02:00"},
    ]
    assert mw.active(chain, _at(2026, 12, 10, 0, 30), BERLIN).end == _at(2026, 12, 10, 2, 0)


def test_monitor_window_suppresses(auth_client: TestClient) -> None:
    R = monitor.Result
    d = "nc.example.org"
    until = datetime.now(UTC) + timedelta(minutes=30)
    fails: dict = {}
    with auth_client.app.state.db.sessionmaker() as db:
        monitor.record(db, [R("host", d, True, 3.0)], fails=fails)
        # im Fenster: Ausfälle melden nichts und zählen nicht
        for _ in range(3):
            assert (
                monitor.record(
                    db, [R("host", d, False, error="x", window_until=until)], fails=fails
                )
                == []
            )
        assert db.get(MonitorState, ("host", d)).status == "maint"
        assert db.scalar(select(Incident)) is None
        daily = db.scalars(select(UptimeDaily)).one()
        assert daily.checks == 1 and daily.down_seconds == 0
        # nach dem Fenster noch aus → nach zwei Fehlschlägen normale Meldung
        assert monitor.record(db, [R("host", d, False, error="x")], fails=fails) == []
        ch = monitor.record(db, [R("host", d, False, error="x")], fails=fails)
        assert ch == [("host", d, "down")]
        assert any(a.action == "host_down" for a in db.scalars(select(AuditEntry)))
        # ein Ausfall von vorher bleibt im Fenster offen und meldet beim Ende „wieder da“
        monitor.record(db, [R("host", d, False, error="x", window_until=until)], fails=fails)
        assert db.get(MonitorState, ("host", d)).status == "down"
        assert monitor.record(db, [R("host", d, True, 2.0)], fails=fails) == [("host", d, "up")]
        # im Fenster erreichbar: zählt normal
        monitor.record(db, [R("host", d, True, 2.0, window_until=until)], fails=fails)
        assert db.get(MonitorState, ("host", d)).status == "up"
        db.commit()


def test_host_api_windows(auth_client: TestClient) -> None:
    win = {"kind": "weekly", "days": [], "start": "00:00", "end": "23:59", "note": "immer"}
    r = auth_client.post(
        "/api/hosts",
        json={
            **HOST,
            "domain": "fenster.example.org",
            "monitor_windows": [win],
            "monitor_grace": 5,
            "status_public": True,
        },
    )
    assert r.status_code in (200, 201), r.text
    h = r.json()["host"]
    assert h["monitor_windows"][0]["note"] == "immer" and h["monitor_grace"] == 5
    assert len(h["monitor_next"]) >= 1
    bad = {**HOST, "domain": "x.example.org", "monitor_windows": [{"kind": "weekly", "start": "x"}]}
    assert auth_client.post("/api/hosts", json=bad).status_code == 422
    # Ausfall im Fenster: Statusseite zeigt Wartung, Monitor das Ende
    with auth_client.app.state.db.sessionmaker() as db:
        R = monitor.Result
        until = datetime.now(UTC) + timedelta(minutes=10)
        monitor.record(db, [R("host", "fenster.example.org", False, error="x", window_until=until)])
        db.commit()
    auth_client.put("/api/settings/general", json={"status_page_enabled": True})
    s = TestClient(auth_client.app).get("/api/status").json()
    svc = s["services"][0]
    assert svc["status"] == "maintenance" and svc["maintenance"]["end"]
    m = auth_client.get("/api/monitor").json()
    row = next(x for x in m["hosts"] if x["domain"] == "fenster.example.org")
    assert (
        row["status"] == "maint" and row["maint_kind"] == "window" and row["maint_note"] == "immer"
    )
    # Änderung landet in der Versionsgeschichte
    hid = h["id"]
    body = {**HOST, "domain": "fenster.example.org", "monitor_windows": [], "status_public": True}
    assert auth_client.put(f"/api/hosts/{hid}", json=body).status_code == 200
    hist = auth_client.get(f"/api/hosts/{hid}/versions").json()
    assert any("monitor_windows" in str(v) for v in hist)
