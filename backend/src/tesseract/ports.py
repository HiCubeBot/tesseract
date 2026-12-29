"""Port-Übersicht (#71): Welche Ports nutzt Tesseract auf welchem Server?

Quellen: Ziele der Hosts (auch deaktivierte und Entwürfe), veröffentlichte Ports laufender
Container (wo die Docker-Anbindung aktiv ist) und von Hand reservierte Ports. „Frei“ heißt also
nur „hier nicht bekannt“ – die Oberfläche sagt das dazu.

Server = Ziel-Adresse. `localhost` und Namen ohne Punkt (Container) gelten je Node, dieselbe
Angabe auf zwei Nodes ist kein Konflikt. Volle Namen werden aufgelöst und mit ihrer IP
zusammengefasst; klappt das nicht rechtzeitig, bleiben sie getrennt.
"""

import asyncio
import ipaddress
import socket
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from tesseract.db.models import Host, Node, Setting

SETTING = "port_reservations"
LOCAL = "localhost"
DNS_TTL = 300.0
DNS_WAIT = 2.0


@dataclass
class Use:
    kind: str  # host | docker | manual
    port: int
    label: str
    node: str | None = None
    host_id: int | None = None
    state: str = "active"  # active | off | draft
    note: str = ""
    id: str | None = None

    def out(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if k != "port"}


@dataclass
class Server:
    key: str
    address: str
    # nur bei Adressen, die je Node gelten
    node_id: int | None = None
    node: str | None = None
    names: set[str] = field(default_factory=set)
    uses: list[Use] = field(default_factory=list)

    @property
    def used(self) -> set[int]:
        return {u.port for u in self.uses}


def normalize(address: str) -> str:
    a = address.strip().strip("[]").rstrip(".").lower()
    try:
        ip = ipaddress.ip_address(a)
    except ValueError:
        return LOCAL if a == LOCAL or a.endswith(".localhost") else a
    return LOCAL if ip.is_loopback else str(ip)


def is_ip(address: str) -> bool:
    try:
        ipaddress.ip_address(address)
    except ValueError:
        return False
    return True


def per_node(address: str) -> bool:
    """Gilt die (normalisierte) Adresse nur auf ihrem Node?"""
    return not is_ip(address) and ("." not in address or address.endswith(".docker.internal"))


class Resolver:
    """Namen → IP, gemerkt für ein paar Minuten. Langsames DNS hält niemanden auf."""

    def __init__(self) -> None:
        self.cache: dict[str, tuple[float, str | None]] = {}

    def lookup(self, name: str) -> str | None:
        try:
            infos = socket.getaddrinfo(name, None, proto=socket.IPPROTO_TCP)
        except (OSError, UnicodeError):
            return None
        ips = {normalize(str(i[4][0])) for i in infos}
        v4 = [i for i in ips if ":" not in i]
        # mehrere Adressen (z. B. Lastverteiler) oder der Controller selbst: nicht zusammenfassen
        return v4[0] if len(v4) == 1 and v4[0] != LOCAL else None

    async def prepare(self, addresses: set[str]) -> None:
        now = time.monotonic()
        todo = [
            a
            for a in addresses
            if not per_node(a) and not is_ip(a) and self.cache.get(a, (0.0, None))[0] < now
        ]

        async def one(name: str) -> None:
            ip = await asyncio.to_thread(self.lookup, name)
            self.cache[name] = (time.monotonic() + DNS_TTL, ip)

        if todo:
            # Nicht abbrechen: Was später fertig wird, gilt beim nächsten Aufruf
            await asyncio.wait([asyncio.create_task(one(a)) for a in todo], timeout=DNS_WAIT)

    def ip(self, name: str) -> str | None:
        return self.cache.get(name, (0.0, None))[1]


def reservations(db: Session) -> list[dict[str, Any]]:
    row = db.get(Setting, SETTING)
    return list(row.value) if row else []


def save_reservations(db: Session, items: list[dict[str, Any]]) -> None:
    row = db.get(Setting, SETTING)
    if row is None:
        db.add(Setting(key=SETTING, value=items))
    else:
        row.value = items


def addresses(db: Session, extra: str = "") -> set[str]:
    out = {normalize(a) for a in db.scalars(select(Host.upstream_host))}
    out |= {normalize(r["address"]) for r in reservations(db)}
    return out | ({normalize(extra)} if extra else set())


class Registry:
    """Alle bekannten Ports, nach Server geordnet."""

    def __init__(
        self,
        db: Session,
        resolver: Resolver,
        published: dict[int, list[dict[str, Any]]] | None = None,
        exclude_id: int | None = None,
    ) -> None:
        self.resolver = resolver
        self.nodes = {n.id: n for n in db.scalars(select(Node))}
        self.servers: dict[str, Server] = {}
        # Rechner des Nodes: veröffentlichte Docker-Ports gelten für `localhost` und seine IPs
        self.docker: dict[str, list[Use]] = {}
        for node_id, items in (published or {}).items():
            if node_id in self.nodes:
                self._docker(self.nodes[node_id], items)
        for h in db.scalars(select(Host).order_by(Host.domain)):
            if h.id == exclude_id:
                continue
            state = "draft" if h.draft else "active" if h.enabled else "off"
            use = Use("host", h.upstream_port, h.domain, h.node.name, h.id, state)
            self.server(h.upstream_host, h.node_id).uses.append(use)
        for r in reservations(db):
            node = self.nodes.get(r.get("node_id") or 0)
            if per_node(normalize(r["address"])) and node is None:
                continue  # Node gelöscht
            use = Use("manual", r["port"], r["note"], node.name if node else None, id=r["id"])
            self.server(r["address"], r.get("node_id")).uses.append(use)
        for node_id in published or {}:
            if node_id in self.nodes:
                self.server(LOCAL, node_id)

    def server(self, address: str, node_id: int | None) -> Server:
        name = normalize(address)
        ip = None
        if per_node(name):
            key = f"{node_id or 0}|{name}"
        else:
            ip = name if is_ip(name) else self.resolver.ip(name)
            key = ip or name
        server = self.servers.get(key)
        if server is None:
            node = self.nodes.get(node_id or 0) if per_node(name) else None
            server = Server(key, ip or name, node.id if node else None, node.name if node else None)
            server.uses = list(self.docker.get(key, []))
            self.servers[key] = server
        if ip and ip != name:
            server.names.add(name)
        return server

    def _docker(self, node: Node, items: list[dict[str, Any]]) -> None:
        ips = {normalize(i) for i in [*(node.public_ips or []), node.agent_ip or ""] if i}
        for p in items:
            use = Use("docker", p["port"], p["name"], node.name)
            for key in [f"{node.id}|{LOCAL}", *([] if p.get("local") else ips)]:
                self.docker.setdefault(key, []).append(use)

    def uses(self, address: str, node_id: int | None, port: int) -> list[Use]:
        return [u for u in self.server(address, node_id).uses if u.port == port]

    def next_free(
        self, address: str, node_id: int | None, start: int, end: int, skip: set[int] | None = None
    ) -> int | None:
        used = self.server(address, node_id).used | (skip or set())
        return next((p for p in range(start, end + 1) if p not in used), None)

    def out(self) -> list[dict[str, Any]]:
        def order(s: Server) -> tuple:
            ip = ipaddress.ip_address(s.address) if is_ip(s.address) else None
            return (0, ip.version, int(ip), "") if ip else (1, 0, 0, s.address + (s.node or ""))

        return [
            {
                "key": s.key,
                "address": s.address,
                "node_id": s.node_id,
                "node": s.node,
                "names": sorted(s.names),
                "ports": [
                    {"port": p, "uses": [u.out() for u in s.uses if u.port == p]}
                    for p in sorted(s.used)
                ],
            }
            for s in sorted(self.servers.values(), key=order)
            if s.uses
        ]


def clean_published(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Veröffentlichte Ports aus dem Status eines Agents – nur gültige Werte."""
    out = []
    for i in (items or [])[:2000]:
        port = i.get("port")
        if isinstance(port, int) and 1 <= port <= 65535:
            name = str(i.get("name", ""))[:128]
            out.append({"name": name, "port": port, "local": bool(i.get("local"))})
    return out


def published_from_docker(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Antwort der Docker-API → veröffentlichte TCP-Ports. `local`: nur auf 127.0.0.1."""
    found: dict[tuple[str, int], bool] = {}
    for c in raw:
        name = (c.get("Names") or [""])[0].lstrip("/")
        for p in c.get("Ports") or []:
            if p.get("Type") != "tcp" or not p.get("PublicPort"):
                continue
            local = str(p.get("IP") or "") in ("127.0.0.1", "::1")
            key = (name, int(p["PublicPort"]))
            found[key] = found.get(key, True) and local
    return [{"name": n, "port": p, "local": v} for (n, p), v in sorted(found.items())]
