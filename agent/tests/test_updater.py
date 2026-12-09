"""Updater-Kanal (#30): Agent übergibt Versionen nur über Dateien, nie an Docker selbst."""

import time
from pathlib import Path

from tesseract_agent.agent import Updater


def _alive(d: Path, age: float = 0.0) -> None:
    (d / "updater.alive").write_text(str(time.time() - age))


def test_no_dir_no_report(tmp_path: Path) -> None:
    assert Updater(None).report() is None
    assert Updater(tmp_path / "fehlt").report() is None
    assert not Updater(None).request("1.2.3")


def test_request_needs_heartbeat(tmp_path: Path) -> None:
    u = Updater(tmp_path)
    assert u.report() == {"available": False, "requested": None, "result": None}
    assert not u.request("1.38.0")  # kein Updater
    _alive(tmp_path, age=300)
    assert not u.request("1.38.0")  # Herzschlag zu alt
    _alive(tmp_path)
    assert u.request("1.38.0")
    assert (tmp_path / "request").read_text().strip() == "1.38.0"
    assert u.report()["requested"] == "1.38.0"


def test_only_plain_versions(tmp_path: Path) -> None:
    _alive(tmp_path)
    u = Updater(tmp_path)
    for bad in ("latest", "1.2", "1.2.3; rm -rf /", "1.2.3\nX=1", "../1.2.3"):
        assert not u.request(bad), bad
    assert not (tmp_path / "request").exists()


def test_once_per_version_retry_after_failure(tmp_path: Path) -> None:
    _alive(tmp_path)
    u = Updater(tmp_path)
    assert u.request("1.38.0")
    (tmp_path / "request").unlink()  # Updater hat übernommen
    (tmp_path / "result").write_text("laeuft 1.38.0")
    assert not u.request("1.38.0")
    (tmp_path / "result").write_text("zurueck 1.38.0 neuer Agent meldet sich nicht")
    assert u.request("1.38.0")
    assert not (tmp_path / "result").exists()  # altes Ergebnis weg


def test_confirm_writes_ok(tmp_path: Path) -> None:
    u = Updater(tmp_path)
    u.confirm("1.38.0")
    assert (tmp_path / "ok").read_text().strip() == "1.38.0"
