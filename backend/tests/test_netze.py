"""Netze (#39): eigene Netze pro Host, Sicherheit je nach Netz, Netz-Regel im Log."""

import json

from fastapi.testclient import TestClient

from tesseract.caddy.config import (
    AreaSpec,
    HostSpec,
    NetRuleSpec,
    NodeSpec,
    build_config,
    tls_policy,
)
from tesseract.logs import parse_access
from tests.conftest import FakeCaddy

HOST = {"domain": "nas.example.org", "node_id": 1, "upstream_host": "10.0.0.9", "upstream_port": 80}
FP = "ab" * 32


def _chain(cfg: dict) -> list[dict]:
    return cfg["apps"]["http"]["servers"]["https"]["routes"][0]["handle"][0]["routes"]


def _host(**kw) -> HostSpec:
    return HostSpec(9, "nas.example.org", "http", "10.0.0.9", 80, **kw)


# ---------- Caddy-Config ----------


def test_rules_in_order_with_fallback() -> None:
    host = _host(
        access="mtls",
        allowed=((FP, "PEM"),),
        waf_mode="block",
        net_rules=(
            NetRuleSpec("Heimnetz", ("192.168.178.0/24",), access="public", waf_mode="detect"),
            NetRuleSpec("Gäste", ("10.0.30.0/24",), access="deny"),
        ),
    )
    cfg = build_config(NodeSpec(admin_listen="x", hosts=[host], access_log_file="/a.log"))
    rules = _chain(cfg)
    assert [r.get("match") for r in rules] == [
        [{"client_ip": {"ranges": ["192.168.178.0/24"]}}],
        [{"client_ip": {"ranges": ["10.0.30.0/24"]}}],
        None,
    ]
    assert all(r.get("terminal") for r in rules[:2])
    # Name der Regel ins Zugriffs-Log
    assert rules[0]["handle"][0] == {
        "handler": "log_append",
        "key": "tesseract_net",
        "value": "Heimnetz",
    }
    assert rules[2]["handle"][0]["value"] == "*"
    # Heimnetz: öffentlich (keine Zertifikats-Sperre), WAF nur protokollieren
    home = json.dumps(rules[0])
    assert "Kein Zugang" not in home and "DetectionOnly" in home
    # Gäste: gesperrt
    assert rules[1]["handle"][-1]["status_code"] == 403
    # alle anderen: wie der Host – Zertifikat und WAF blockierend
    rest = json.dumps(rules[2])
    assert FP in rest and "SecRuleEngine On" in rest


def test_mtls_soft_when_a_net_is_public() -> None:
    """Caddy entscheidet beim Handshake nach SNI – mit einem Netz ohne Zertifikatspflicht
    muss der Handshake ohne Zertifikat gehen (verify_if_given), geprüft wird pro Anfrage."""
    strict = _host(access="mtls", allowed=((FP, "PEM"),))
    assert tls_policy(strict, "CA")["client_authentication"]["mode"] == "require_and_verify"
    soft = _host(
        access="mtls",
        allowed=((FP, "PEM"),),
        net_rules=(NetRuleSpec("Heim", ("192.168.0.0/16",), access="public"),),
    )
    assert tls_policy(soft, "CA")["client_authentication"]["mode"] == "verify_if_given"
    # öffentlicher Host, aber ein Netz nur mit Zertifikat → Zertifikat wird erfragt
    ask = _host(net_rules=(NetRuleSpec("Gäste", ("10.0.30.0/24",), access="mtls"),))
    assert ask.needs_client_auth
    assert tls_policy(ask, "CA")["client_authentication"]["mode"] == "verify_if_given"


def test_rules_with_areas_and_internal() -> None:
    host = _host(
        internal=True,
        login=True,
        areas=(AreaSpec(paths=("/api",), login=False),),
        net_rules=(NetRuleSpec("VPN", ("10.8.0.0/24",), login=False),),
    )
    cfg = build_config(
        NodeSpec(
            admin_listen="x",
            hosts=[host],
            hostauth_url="http://t:8000",
            internal_networks=("10.8.0.0/24",),
        )
    )
    chain = _chain(cfg)
    # „nur intern“ zuerst, dann die Regeln
    assert chain[0]["handle"][0]["abort"] is True
    vpn, rest = chain[1], chain[2]
    # ohne Zugriffs-Log kein log_append
    assert vpn["handle"][0]["handler"] == "subroute"
    # VPN: keine Anmeldung; Bereiche gelten innerhalb jeder Regel weiter
    assert "/api/hostauth/" not in json.dumps(vpn)
    assert vpn["handle"][0]["routes"][0]["match"] == [{"path": ["/api", "/api/*"]}]
    # alle anderen: mit Anmeldung, /api ohne
    assert "/api/hostauth/9/verify" in json.dumps(rest)
    assert "/api/hostauth/" not in json.dumps(rest["handle"][0]["routes"][0])


def test_client_ip_behind_trusted_proxy() -> None:
    host = _host(net_rules=(NetRuleSpec("Heim", ("192.168.0.0/16",), waf_mode="off"),))
    cfg = build_config(
        NodeSpec(admin_listen="x", hosts=[host], trusted_proxies=("173.245.48.0/20",))
    )
    server = cfg["apps"]["http"]["servers"]["https"]
    assert server["client_ip_headers"] == ["X-Forwarded-For"]
    assert "client_ip" in _chain(cfg)[0]["match"][0]


def test_log_parses_net() -> None:
    line = json.dumps(
        {
            "msg": "handled request",
            "ts": 1796000000.0,
            "request": {"remote_ip": "192.168.178.5", "host": "nas.example.org", "uri": "/"},
            "status": 200,
            "tesseract_net": "Heimnetz",
        }
    )
    assert parse_access(line)["net"] == "Heimnetz"


# ---------- API ----------


def test_api_networks_and_rules(auth_client: TestClient, caddy: FakeCaddy) -> None:
    lst = auth_client.post(
        "/api/ip-lists",
        json={
            "name": "Heimnetz",
            "description": "VLAN 1, Fritzbox",
            "entries": ["192.168.178.0/24"],
        },
    ).json()
    body = {
        **HOST,
        "access": "mtls",
        "networks": [{"name": "IoT", "entries": ["10.0.20.0/24"], "note": "VLAN 20, Keller"}],
        "net_rules_enabled": True,
        "net_rules": [
            {"list_ids": [lst["id"]], "access": "public", "waf_mode": "detect"},
            {"own_networks": ["IoT"], "access": "deny"},
        ],
    }
    # eigenes Netz muss es geben
    bad = {**body, "net_rules": [{"own_networks": ["Gibtsnicht"]}]}
    assert auth_client.post("/api/hosts", json=bad).status_code == 422
    # Regel ohne Netz
    bad = {**body, "net_rules": [{"access": "deny"}]}
    assert auth_client.post("/api/hosts", json=bad).status_code == 422
    r = auth_client.post("/api/hosts", json=body)
    assert r.status_code == 201, r.text
    host = r.json()["host"]
    assert host["networks"][0]["note"] == "VLAN 20, Keller"
    assert [x["name"] for x in host["net_rules"]] == ["Heimnetz", "IoT"]
    route = next(
        x
        for x in caddy.last["apps"]["http"]["servers"]["https"]["routes"]
        if x.get("@id") == f"host-{host['id']}"
    )
    dump = json.dumps(route)
    assert "192.168.178.0/24" in dump and "10.0.20.0/24" in dump
    # Netz wird benutzt → nicht löschbar, „genutzt von“ zeigt den Host
    lists = auth_client.get("/api/ip-lists").json()
    assert lists[0]["used_by"] == ["nas.example.org"]
    assert auth_client.delete(f"/api/ip-lists/{lst['id']}").status_code == 409
    # Netz ändern → Regel bekommt die neuen Bereiche
    auth_client.put(
        f"/api/ip-lists/{lst['id']}",
        json={"name": "Heimnetz", "description": "", "entries": ["192.168.1.0/24"]},
    )
    assert "192.168.1.0/24" in json.dumps(caddy.last)
    # Schalter aus → Regeln bleiben gespeichert, gelten aber nicht
    r = auth_client.put(f"/api/hosts/{host['id']}", json={**body, "net_rules_enabled": False})
    assert r.status_code == 200
    assert "tesseract_net" not in json.dumps(caddy.last) and "10.0.20.0/24" not in json.dumps(
        caddy.last
    )
    assert len(r.json()["host"]["net_rules"]) == 2
    # Verlauf: Regeln mit Netz-Namen, Wiederherstellen
    versions = auth_client.get(f"/api/hosts/{host['id']}/versions").json()
    assert any(c["field"] == "net_rules_enabled" for v in versions for c in v["changes"])
    r = auth_client.post(f"/api/hosts/{host['id']}/versions/1/restore")
    assert r.status_code == 200, r.text
    assert r.json()["host"]["net_rules_enabled"] is True
    assert r.json()["host"]["net_rules"][0]["list_ids"] == [lst["id"]]


def test_search_net() -> None:
    from sqlalchemy import select

    from tesseract.db.models import LogEntry
    from tesseract.logs import apply_query

    assert "log_entries.net" in str(apply_query(select(LogEntry), "net:Heimnetz"))
