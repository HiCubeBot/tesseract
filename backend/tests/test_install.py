"""Installationsskript für Nodes."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeCaddy

ROOT_PEM = "-----BEGIN CERTIFICATE-----\nMIIBTEST\n-----END CERTIFICATE-----"


def test_script_public_domain(auth_client: TestClient) -> None:
    r = auth_client.get("/install/node.sh")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/x-shellscript")
    s = r.text
    assert s.startswith("#!/bin/sh") and 'CONTROLLER="https://tesseract.example.org"' in s
    assert "__" not in s.replace("__init__", "")  # alle Platzhalter ersetzt
    assert "TESSERACT_AGENT_CONTROLLER: ${TESSERACT_CONTROLLER:?" in s  # Compose unverändert
    assert "CA_PEM=''" in s  # öffentliche Domain: keine CA nötig
    # ohne Anmeldung erreichbar
    assert TestClient(auth_client.app).get("/install/node.sh").status_code == 200


def test_join_returns_install_command(auth_client: TestClient) -> None:
    auth_client.post("/api/ca/setup", json={"passphrase": "root-passphrase-123"})
    join = auth_client.post("/api/nodes", json={"name": "pi"}).json()["join"]
    assert join["install_command"] == (
        "curl -fsSL https://tesseract.example.org/install/node.sh | sudo sh -s -- "
        f"--token {join['token']}"
    )
    script = auth_client.get("/install/node.sh").content
    assert join["install_sha256"] == hashlib.sha256(script).hexdigest()


def test_internal_domain_ships_caddy_ca(settings, caddy: FakeCaddy) -> None:
    from tesseract.app import create_app
    from tests.conftest import ADMIN_PASSWORD  # noqa: F401

    settings.controller_domain = "tesseract.lan"
    settings.admin_password = "install-test-12345"
    app = create_app(settings)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/pki/ca/local":
            return httpx.Response(200, json={"root_certificate": ROOT_PEM})
        return caddy.handler(request)

    app.state.caddy_transport = httpx.MockTransport(handler)
    with TestClient(app) as c:
        s = c.get("/install/node.sh").text
        assert f"CA_PEM='{ROOT_PEM}'" in s
        c.post("/api/auth/login", json={"username": "admin", "password": "install-test-12345"})
        c.post("/api/ca/setup", json={"passphrase": "root-passphrase-123"})
        join = c.post("/api/nodes", json={"name": "pi"}).json()["join"]
        assert join["install_command"].startswith(
            "curl -fsSLk https://tesseract.lan/install/node.sh -o tesseract-node.sh && "
        )
        assert join["install_sha256"] in join["install_command"]


@pytest.mark.skipif(shutil.which("sh") is None, reason="keine POSIX-Shell")
def test_script_syntax(auth_client: TestClient, tmp_path) -> None:
    p = tmp_path / "node.sh"
    p.write_bytes(auth_client.get("/install/node.sh").content)
    r = subprocess.run(["sh", "-n", str(p)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_compose_template_matches_repo() -> None:
    """Die Vorlage im Skript und docker/node/compose.yaml dürfen nicht auseinanderlaufen."""
    from importlib import resources
    from pathlib import Path

    bundled = (
        resources.files("tesseract.install")
        .joinpath("node-compose.yaml")
        .read_text(encoding="utf-8")
    )
    repo = Path(__file__).parents[2] / "docker" / "node" / "compose.yaml"
    assert bundled == repo.read_text(encoding="utf-8")


# ---------- Updater-Dienst (#30) ----------

FAKE_DOCKER = """
docker() {
  echo "$*" >> "$LOG"
  case "$*" in
    *" pull "*) [ -z "${FAIL_PULL:-}" ] ;;
    *" up -d "*)
      [ -n "${AGENT_OK:-}" ] && echo "$AGENT_OK" > "$TESSERACT_UPDATE_DIR/ok"
      return 0 ;;
  esac
}
"""


def _updater_script() -> str:
    import yaml

    repo = Path(__file__).parents[2] / "docker" / "node" / "compose.yaml"
    d = yaml.safe_load(repo.read_text(encoding="utf-8"))
    return d["configs"]["updater-script"]["content"].replace("$$", "$")


def _run_updater(tmp_path: Path, request: str, **env: str) -> tuple[str, str, str]:
    sh = shutil.which("sh")
    if sh is None:
        pytest.skip("keine sh")
    node = tmp_path / "node"
    q = tmp_path / "update"
    node.mkdir()
    q.mkdir()
    (node / ".env").write_text("TESSERACT_CONTROLLER=https://c\nTESSERACT_VERSION=1.37.0\n")
    (q / "request").write_text(request + "\n")
    (tmp_path / "fake.sh").write_text(FAKE_DOCKER, newline="\n")
    (tmp_path / "updater.sh").write_text(_updater_script(), newline="\n")
    full = {
        **os.environ,
        "TESSERACT_NODE_DIR": node.as_posix(),
        "TESSERACT_UPDATE_DIR": q.as_posix(),
        "TESSERACT_UPDATE_TRIES": "2",
        "TESSERACT_UPDATE_PAUSE": "0",
        "TESSERACT_UPDATE_ONCE": "1",
        "LOG": (tmp_path / "docker.log").as_posix(),
        **env,
    }
    cmd = f". '{(tmp_path / 'fake.sh').as_posix()}'; . '{(tmp_path / 'updater.sh').as_posix()}'"
    r = subprocess.run([sh, "-c", cmd], env=full, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    log = (tmp_path / "docker.log").read_text() if (tmp_path / "docker.log").exists() else ""
    return (q / "result").read_text().strip(), (node / ".env").read_text(), log


def test_updater_ok(tmp_path: Path) -> None:
    result, env, log = _run_updater(tmp_path, "1.38.0", AGENT_OK="1.38.0")
    assert result == "ok 1.38.0"
    assert "TESSERACT_VERSION=1.38.0" in env and "TESSERACT_CONTROLLER=https://c" in env
    assert "pull caddy agent" in log and "up -d caddy agent" in log
    assert not (tmp_path / "update" / "request").exists()


def test_updater_rolls_back(tmp_path: Path) -> None:
    """Neuer Agent meldet sich nicht → alte Version zurück."""
    result, env, log = _run_updater(tmp_path, "1.38.0")
    assert result.startswith("zurueck 1.38.0")
    assert "TESSERACT_VERSION=1.37.0" in env
    assert log.count("up -d caddy agent") == 2


def test_updater_pull_fails(tmp_path: Path) -> None:
    result, env, log = _run_updater(tmp_path, "1.38.0", FAIL_PULL="1")
    assert result.startswith("fehler 1.38.0") and "TESSERACT_VERSION=1.37.0" in env
    assert "up -d" not in log


def test_updater_rejects_odd_versions(tmp_path: Path) -> None:
    result, env, log = _run_updater(tmp_path, "1.38.0;reboot")
    assert result.startswith("fehler") and "TESSERACT_VERSION=1.37.0" in env and not log
