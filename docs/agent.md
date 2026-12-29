# Tesseract-Agent

**Deutsch** · [English](en/agent.md)

Der Agent läuft neben Caddy auf jedem weiteren Node. Er baut die Verbindung zum Controller
**selbst und ausgehend** auf (HTTPS mit Client-Zertifikat). Deshalb funktioniert er hinter NAT
und braucht keinen offenen Admin-Port und kein VPN. Den lokalen Caddy im Compose-Stack des
Controllers spricht der Controller weiterhin direkt an (Node `local`).

```
  Raspberry Pi (hinter NAT)                      Controller
 ┌───────────────────────────┐  HTTPS + mTLS   ┌────────────────────────┐
 │ Caddy  ◄── Admin-API ──┐  │  nur ausgehend  │ Caddy (Controller-     │
 │                        │  │ ──────────────► │ Domain) → FastAPI      │
 │        Tesseract-Agent ┘  │                 │ /api/agent/*           │
 └───────────────────────────┘                 └────────────────────────┘
```

Paket und Image: `agent/` (Python 3.13, nur `httpx` und `cryptography`).

## Node hinzufügen

1. **Controller › Nodes › Node hinzufügen** – Name (z. B. `pi-eltern`) und Standort. Der
   Controller zeigt ein **Beitritts-Token** (30 Minuten gültig, einmal verwendbar) und einen
   fertigen **Installationsbefehl**. Voraussetzung: die Zertifizierungsstelle ist
   eingerichtet, denn sie signiert die Node-Zertifikate.
2. **Auf dem neuen Server** (Linux mit Docker) den Befehl ausführen:
   ```bash
   curl -fsSL https://tesseract.beispiel.de/install/node.sh | sudo sh -s -- --token <Token>
   ```
   Das Skript vom Controller legt `/opt/tesseract-node` an (Compose-Datei, `.env` mit Rechten
   600), lädt die Images, startet Caddy und Agent und zeigt den Schlüssel-Fingerabdruck an.

   | Option | Wirkung |
   |---|---|
   | `--install-docker` | Docker über get.docker.com installieren, falls es fehlt |
   | `--registry-token T` (`--registry-user U`) | Anmeldung an der Registry, wenn die Images nicht öffentlich sind (Token mit `read:packages`) |
   | `--dir PFAD` | anderer Ordner statt `/opt/tesseract-node` |
   | `--update` | vorhandene Installation auf die Version des Controllers bringen |
   | `--updater` / `--no-updater` | Updates aus dem Controller erlauben bzw. wieder abschalten ([unten](#nodes-aus-dem-controller-aktualisieren)) |
   | `--uninstall --yes` | Container, Volumes und Ordner entfernen |

   **Interne Controller-Domain** (z. B. `tesseract.lan`, Zertifikat aus Caddys eigener CA): Der
   Befehl lädt das Skript dann mit `-k`, prüft aber vorher dessen **SHA-256-Prüfsumme**. Das
   Skript bringt die CA mit (vom Controller-Caddy, `/pki/ca/local`), der Agent vertraut damit
   nur diesem Controller.

   **Ohne Internet** auf dem Node: Images vorher einspielen
   (`docker save … | ssh node docker load`); das Skript nutzt sie, wenn die Registry nicht
   erreichbar ist.

   Von Hand geht es weiterhin mit der Vorlage [`docker/node/compose.yaml`](../docker/node/compose.yaml)
   ```bash
   cat > .env <<'EOF'
   TESSERACT_CONTROLLER=https://tesseract.beispiel.de
   TESSERACT_JOIN_TOKEN=<Token aus dem Controller>
   EOF
   docker compose up -d
   docker compose logs agent
   ```
   Der Agent erzeugt seinen Schlüssel (ECDSA P-256) selbst, schickt eine Zertifikatsanfrage
   (CSR) und gibt den **Fingerabdruck seines Schlüssels** aus.
3. **Im Controller bestätigen**: Die Anfrage erscheint unter Nodes (und in der Übersicht) mit
   Rechnername und Schlüssel-Fingerabdruck. Bestätigen Sie nur, wenn der Fingerabdruck mit der
   Ausgabe des Agents übereinstimmt. Der Controller signiert die CSR mit dem
   Geräte-Zwischenzertifikat (CN `node:<name>`, EKU clientAuth, 2 Jahre).
4. Der Agent holt Zertifikat und Agent-Token **genau einmal** ab und verbindet sich ab dann
   nur noch per mTLS. Danach lassen sich dem Node unter Proxy-Hosts Hosts zuweisen.

Ohne Docker geht es genauso mit der Kommandozeile:

```bash
cd agent && uv sync
uv run tesseract-agent join --controller https://tesseract.beispiel.de --token <Token>
uv run tesseract-agent run        # verbunden bleiben
uv run tesseract-agent status
```

Ist der Agent neu aufzusetzen (Daten weg, neuer Rechner): **Neues Token** am Node erzeugen
und erneut beitreten. Mit der Bestätigung verliert das alte Zertifikat seine Gültigkeit.

## Was der Agent tut

| Aufgabe | Wie |
|---|---|
| **Config** | Long-Polling `GET /api/agent/config?known=<hash>&force=<n>&wait=25`. Bei einer Änderung kommt die komplette Config, der Agent lädt sie per `POST /load` in Caddy. Lehnt Caddy sie ab, läuft der alte Stand weiter und der Fehler wird gemeldet; derselbe Stand wird nicht erneut versucht. |
| **Status** | Alle 30 s und direkt nach jedem Laden: geladene und **laufende** Config (Prüfsumme), erkannte Module, Agent- und Caddy-Version. |
| **Abweichung** | Weicht die laufende Config von der geladenen ab (jemand hat Caddy direkt geändert), schickt der Agent sie mit (Base64-JSON). Der Controller zeigt die Unterschiede pro Host. |
| **Logs** | Neue Zeilen aus Caddys Zugriffs- und WAF-Log landen zuerst in einem Puffer auf der Platte (`/data/waf-buffer.jsonl`, höchstens 200 000 Zeilen, die ältesten fallen zuerst weg) und werden über `POST /api/agent/logs` nachgeliefert. Sie erscheinen in Logs und Statistik; WAF-Treffer zählen für die Auto-Sperre wie die des lokalen Caddy. |
| **Metriken** | Wenn der Controller es in der Antwort auf den Status verlangt, schickt der Agent die `caddy_*`-Metriken seines Caddy mit. |
| **Aufgaben** (ab 1.1) | Mit dem Long-Polling (`tasks=1`) holt der Agent auch Aufgaben ab: Erreichbarkeit eines Ziels vom Node aus (TCP), die Zertifikate, die sein Caddy für bestimmte Namen ausliefert, Vorschaubilder (1.45) und ob Integrationen erreichbar sind (1.49). Ergebnisse gehen an `POST /api/agent/tasks/{id}`. Hinweis: Der Agent läuft im eigenen Container – `127.0.0.1` meint dort den Agent, nicht Caddy. |
| **Module** | Über Caddys `/adapt` (nichts wird geladen): `http.handlers.waf` (Coraza) und `dns.providers.cloudflare`. Fehlt ein Modul, warnt die Nodes-Seite. |

Ist der Controller nicht erreichbar, läuft Caddy mit dem zuletzt geladenen Stand weiter
(`--resume`), und der Agent versucht es mit wachsender Pause (bis 60 s) erneut. Nach 90 s
ohne Kontakt zeigt der Controller den Node als **offline**.

**Neustart ohne Controller (ab 1.4):** Startet Caddy neu, lädt es per `--resume` seinen
gespeicherten Stand (Volume `caddy-config`). Fehlt der – Volume neu angelegt, Caddy ohne
`--resume` gestartet –, kommt Caddy nur mit der Admin-API hoch. Der Agent prüft alle 10 s, ob
Caddy ohne Config läuft, und lädt dann seine eigene Kopie des zuletzt geladenen Stands
(`/data/last-config.json`, nur für den Agent lesbar) – ohne den Controller zu fragen. Eine
absichtlich geänderte, aber nicht leere Config fasst der Agent nicht an (das ist eine
Abweichung, siehe unten).

**CA-Wechsel (ab 1.4):** Stammt das Node-Zertifikat nicht mehr vom aktiven Zwischenzertifikat,
sagt der Controller das in der Antwort auf den Status (`renew_cert`), und der Agent erneuert
sein Zertifikat sofort statt erst 60 Tage vor Ablauf.

## Abweichung: überschreiben oder übernehmen

- **Mit Controller überschreiben**: Der Controller zählt `force` hoch, und der Agent lädt den
  Stand des Controllers neu, auch wenn sich dort nichts geändert hat.
- **Änderung übernehmen**: Die laufende Config gilt als in Ordnung und wird nicht mehr als
  Abweichung gemeldet. Sie bleibt nur so lange, bis der Controller die nächste Änderung an
  diesen Node überträgt. In die Hosts des Controllers wird sie **nicht** übernommen;
  dauerhafte Änderungen gehören in den Controller.

Beim lokalen Node prüft der Controller selbst alle 30 Sekunden die laufende Config.

## Sicherheit

- Der Agent authentifiziert sich doppelt: mit dem **Node-Zertifikat** (Caddy auf der
  Controller-Domain prüft es gegen das Zwischenzertifikat und reicht den Fingerabdruck weiter)
  **und** mit dem **Agent-Token** (`Authorization: Bearer …`, im Controller nur als SHA-256).
- `/api/agent/*` bleibt auch bei „Oberfläche nur mit Admin-Zertifikat“ ohne Admin-Zertifikat
  erreichbar; die Prüfung macht der Controller selbst. Beitritt und Abholen sind wie die
  Einladungsseite pro IP gebremst.
- Node-Zertifikate stehen in keiner Freigabeliste und öffnen deshalb keine Hosts.
- Die Admin-API von Caddy bleibt im internen Docker-Netz des Nodes und wird nie veröffentlicht.
- Die Config enthält Geheimnisse (z. B. den Cloudflare-Token für DNS-01) im Klartext, denn
  Caddy braucht sie so. Sie geht nur über die mTLS-Verbindung.

## Einstellungen

| Variable | Standard | Bedeutung |
|---|---|---|
| `TESSERACT_AGENT_CONTROLLER` | – | Adresse des Controllers, z. B. `https://tesseract.beispiel.de` (nur für den Beitritt) |
| `TESSERACT_AGENT_JOIN_TOKEN` | – | Beitritts-Token; nach dem Beitritt ohne Wirkung |
| `TESSERACT_AGENT_DATA_DIR` | `data` (Image: `/data`) | Schlüssel, Zertifikat, Zustand, WAF-Puffer |
| `TESSERACT_AGENT_CADDY_ADMIN_URL` | `http://caddy:2019` | Admin-API des Caddy auf diesem Node |
| `TESSERACT_AGENT_CADDY_ADMIN_LISTEN` | `0.0.0.0:2019` | Admin-Adresse in der erzeugten Config; muss zur Admin-URL passen |
| `TESSERACT_AGENT_ACCESS_LOG` | – | Zugriffs-Log von Caddy (gemeinsames Volume) |
| `TESSERACT_AGENT_WAF_LOG` | – | WAF-Log von Caddy (gemeinsames Volume) |
| `TESSERACT_AGENT_CONTROLLER_CA` | – | CA-Datei, wenn das Zertifikat des Controllers nicht öffentlich vertraut ist (z. B. Caddys lokale CA bei `tesseract.lan`) |
| `TESSERACT_AGENT_CADDY_TLS_ADDRESS` | Host der Admin-URL, Port 443 | HTTPS-Port des Caddy für die Zertifikatsübersicht |
| `TESSERACT_AGENT_DOCKER_HOST` | – | Docker-API für Hosts aus Container-Labels, z. B. `tcp://docker-proxy:2375` (Socket-Proxy, nur Lesen) oder `unix:///var/run/docker.sock`. Leer = keine Container melden |
| `TESSERACT_AGENT_PREVIEW_URL` | – | Gotenberg auf diesem Node für Vorschaubilder (in der Vorlage schon gesetzt) |
| `TESSERACT_AGENT_CADDY_BIN` | `caddy` | Caddy-Programm für die Versionsanzeige. Im Docker-Betrieb meist nicht vorhanden, dann zeigt der Controller „–“ |
| `TESSERACT_AGENT_LOG_LEVEL` | `info` | Log-Level |

## Schnittstelle

| Methode & Pfad | Anmeldung | Zweck |
|---|---|---|
| `GET /install/node.sh` | – | Installationsskript (ohne Geheimnisse; Token kommt als Argument) |
| `POST /api/agent/join` | Beitritts-Token | CSR, Rechnername, Version → `node_id`, Abhol-Geheimnis |
| `GET /api/agent/join/{node_id}` | `X-Join-Secret` | `202` wartet · `200` Zertifikat, Kette, Agent-Token (einmalig) · `403` abgelehnt |
| `GET /api/agent/config` | Zertifikat + Token | Soll-Config (Long-Polling, `204` ohne Änderung) |
| `POST /api/agent/status` | Zertifikat + Token | Status, laufende Config bei Abweichung |
| `POST /api/agent/tasks/{id}` | Zertifikat + Token | Ergebnis einer Aufgabe (ab 1.1) |
| `POST /api/agent/renew` | Zertifikat + Token | Node-Zertifikat erneuern (ab 1.0) |
| `POST /api/agent/logs` | Zertifikat + Token | gepufferte Zugriffs- und WAF-Log-Zeilen |
| `POST /api/agent/waf` | Zertifikat + Token | nur WAF-Zeilen (Agent 0.1) |

## Entwicklung

```bash
cd agent
uv sync
uv run pytest && uv run ruff check . && uv run ruff format --check .
docker build -t tesseract-agent:dev agent/     # aus der Repo-Wurzel
```

## Nodes aus dem Controller aktualisieren

Läuft ein Agent mit einer älteren Version als der Controller, zeigt **Nodes** „Update
verfügbar“. Nach drei Tagen kommt einmal die Benachrichtigung „Node veraltet“.

**Mit Updater** (empfohlen, wenn die Nodes nicht von Hand gepflegt werden):

```bash
curl -fsSL https://tesseract.beispiel.de/install/node.sh | sudo sh -s -- --update --updater
```

Das schaltet das Compose-Profil `updater` ein (`COMPOSE_PROFILES` und `TESSERACT_NODE_DIR` in der
`.env`). Danach gibt es auf der Karte des Nodes **Aktualisieren** und oben **Alle aktualisieren**.

Ablauf:

1. Der Controller setzt die Zielversion (seine eigene). Es läuft immer **nur ein Node
   gleichzeitig**; die übrigen warten.
2. Der Agent bekommt die Version mit der Antwort auf seine Statusmeldung und legt sie in das
   gemeinsame Volume `agent-update`. Der Agent selbst hat **keinen** Zugriff auf Docker.
3. Der Dienst `updater` (Image `docker:cli`, ohne Netzwerk, ohne Capabilities) prüft das Format
   der Version, trägt sie als `TESSERACT_VERSION` in die `.env` ein, lädt die Images und startet
   Caddy und Agent neu.
4. Meldet sich der neue Agent nicht binnen 3 Minuten, stellt der Updater die **alte Version
   wieder her**. Der Controller markiert den Node dann als fehlgeschlagen und hält das Update
   der übrigen Nodes an. Ohne Rückmeldung nach 10 Minuten gilt das Update ebenfalls als
   fehlgeschlagen.

Start, Erfolg und Fehler stehen im Audit-Log und lösen Benachrichtigungen aus
(„Node aktualisiert“, „Node-Update fehlgeschlagen“).

> **Sicherheit:** Der Updater bindet den Docker-Socket ein und hat damit faktisch Root-Rechte auf
> dem Node. Er nimmt nur eine Versionsnummer (`1.2.3`) aus einer Datei entgegen, hat kein
> Netzwerk und startet nur `caddy` und `agent` neu. Wer das nicht möchte, lässt das Profil aus
> und aktualisiert von Hand: Nodes zeigt dann den passenden Befehl
> (`… node.sh | sudo sh -s -- --update`).

Einstellbar über die `.env` des Nodes: `TESSERACT_UPDATE_TRIES` (Versuche à
`TESSERACT_UPDATE_PAUSE` Sekunden, Standard 36 × 5), `UPDATER_DOCKER_VERSION` (Standard `28-cli`).
