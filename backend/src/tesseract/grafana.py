"""Grafana-Dashboards von Tesseract.

Quelle sind die JSON-Dateien in `docker/grafana/dashboards` – dieselben Dateien nutzt das
Provisioning des optionalen Grafana im Compose-Stack, und das Image legt sie unter
`/app/grafana` ab (`TESSERACT_GRAFANA_DIR`). Der Download unter Einstellungen › Metriken liefert
sie unverändert aus, so können erzeugtes und eingechecktes Dashboard nicht auseinanderlaufen.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

# Art → Dateiname
DASHBOARDS = {
    "prometheus": "tesseract-metriken.json",
    "loki": "tesseract-loki.json",
    "victorialogs": "tesseract-victorialogs.json",
}
REPO_DIR = Path(__file__).resolve().parents[3] / "docker" / "grafana" / "dashboards"


def dashboard_dir() -> Path:
    from tesseract.config import get_settings

    return get_settings().grafana_dir or REPO_DIR


def dashboard_path(kind: str = "prometheus") -> Path:
    if kind not in DASHBOARDS:
        raise KeyError(kind)
    return dashboard_dir() / DASHBOARDS[kind]


@lru_cache(maxsize=8)
def _read(path: Path) -> bytes:
    return path.read_bytes()


def dashboard_bytes(kind: str = "prometheus") -> bytes:
    """Die Datei genau so, wie sie im Repository liegt."""
    return _read(dashboard_path(kind))


def dashboard(kind: str = "prometheus") -> dict[str, Any]:
    return json.loads(dashboard_bytes(kind))
