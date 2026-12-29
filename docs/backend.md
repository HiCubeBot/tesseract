# Backend (Controller)

**Deutsch** · [English](en/backend.md)

Python 3.13 · FastAPI · SQLAlchemy 2 + Alembic (SQLite) · argon2 · verwaltet mit [uv](https://docs.astral.sh/uv/).

## Starten

```bash
cd backend
cp .env.example .env      # Reload an, Cookie ohne HTTPS, Daten in backend/data
uv sync
uv run tesseract          # Controller auf :8000
```

Beim **ersten Start** legt der Controller den Admin `admin` mit einem Zufallspasswort an und
schreibt es **einmalig ins Log** – außer `TESSERACT_ADMIN_PASSWORD` ist gesetzt: Dann gilt dieses
Passwort bei jedem Start (auch für einen bestehenden Admin, Sessions werden beendet), und die
Oberfläche bietet keinen Passwortwechsel an. Passwort vergessen? Nur lokal auf dem Controller:

```bash
uv run tesseract admin reset                               # Entwicklung
docker compose exec tesseract tesseract admin reset        # Container
```

Das setzt ein neues Zufallspasswort und beendet alle Sessions.

API-Doku (Swagger): <http://127.0.0.1:8000/api/docs>

## Aufbau

```
backend/
  pyproject.toml          Abhängigkeiten, Ruff- und pytest-Konfiguration
  uv.lock                 gelockte Versionen (einchecken!)
  src/tesseract/
    __init__.py           Version, Einstiegspunkt `tesseract`
    cli.py                serve · admin reset · db upgrade
    config.py             Einstellungen (Env-Präfix TESSERACT_)
    app.py                create_app(): API unter /api, optional Frontend unter /
    bootstrap.py          Start: Migrationen, erster Admin, lokaler Node
    auth.py               Passwörter, Sessions, Login-Bremse
    audit.py              Audit-Einträge schreiben
    deps.py               FastAPI-Abhängigkeiten (DB-Session, angemeldeter Admin)
    services.py           Hosts, Versionen, Einstellungen, Übertragen an Nodes
    pki.py                Root, Zwischenzertifikat, Client-Zertifikate, PKCS#12
    identity.py           CA einrichten, Geräte ausstellen und sperren
    secretbox.py          Verschlüsselung von Geheimnissen (AES-GCM) mit dem Hauptschlüssel
    nodes.py              Nodes mit Agent: Beitritt, Status, Abweichung, Modul-Erkennung
    logs.py               Zugriffs-/WAF-Logs einlesen, WAF zuordnen, GeoIP, Suche
    stats.py              Statistik aus den Logs
    metrics.py            Prometheus-Text, grafana.py: Dashboard
    notify.py             Benachrichtigungen (ntfy, Webhook, E-Mail)
    checks.py             Vorab-Prüfungen (Domain frei, DNS, Ziel erreichbar)
    integrations.py       Stand der angebundenen Dienste
    privacy.py            Datenschutz: Fristen, Auskunft, Löschen
    caddy/
      config.py           erzeugt die komplette Caddy-JSON-Config eines Nodes
      client.py           POST /load an die Caddy-Admin-API
    db/
      models.py           Datenmodell
      migrations/         Alembic (Migrationen laufen beim Start automatisch)
    api/                  Router: health, auth, audit …
  tests/                  pytest (eigene SQLite-DB pro Test)
```

## Anmeldung & Sessions

- `POST /api/auth/login` → Session-Cookie `tesseract_session` (HttpOnly, SameSite=Strict,
  Secure außer bei `TESSERACT_COOKIE_SECURE=false`). In der DB steht nur der SHA-256 des Tokens.
- Ohne „angemeldet bleiben“ gilt die Session 12 h als Browser-Cookie, mit 30 Tage.
- Nach 5 Fehlversuchen in 5 Minuten wird die IP für den Rest des Fensters gebremst (`429`).
- Passwortwechsel (`POST /api/auth/password`) beendet alle Sessions.
- Anmeldungen, Fehlversuche und Passwortwechsel landen im Audit-Log.

## API (Phase 1)

Alle Endpunkte außer `/api/health`, `/api/auth/login` und den öffentlichen Seiten (siehe
[security.md](security.md#angriffsfläche)) brauchen eine Session.

| Methode & Pfad | Zweck |
|---|---|
| `POST /api/auth/login` · `POST /api/auth/logout` · `GET /api/auth/me` | Anmeldung |
| `POST /api/auth/password` | Passwort ändern (beendet alle Sessions) |
| `GET /api/hosts` · `POST /api/hosts` | Hosts auflisten / anlegen (`draft: true` = nur speichern) |
| `GET/PUT/DELETE /api/hosts/{id}` | Host lesen / ändern / löschen – jede Änderung wird übertragen |
| `POST /api/hosts/check` | Vorab-Prüfungen für Domain und Ziel |
| `POST /api/hosts/preview` | Caddy-Route, die für einen Host erzeugt würde |
| `GET /api/hosts/{id}/versions[/{v}]` | Verlauf mit Änderungen, Caddy-Route vorher/nachher |
| `POST /api/hosts/{id}/versions/{v}/restore` | Version wiederherstellen (= neue Version) |
| `GET /api/nodes` · `GET /api/nodes/{id}/config` · `POST /api/nodes/{id}/apply` | Nodes, erzeugte Config, erneut übertragen (Agent-Nodes: Soll-Stand setzen) |
| `GET/PUT /api/settings/general` | Let's-Encrypt-E-Mail und weitere allgemeine Einstellungen (öffentliche IPs stehen ab 1.4.1 am Node: `PUT /api/nodes/{id}` mit `public_ips`) |
| `GET /api/audit` | Audit-Log (`q`, `limit`, `before_id`) |

### Speichern & übertragen

1. Änderung wird mit neuer Version und Audit-Eintrag gespeichert.
2. Der Controller erzeugt die **komplette** Config des betroffenen Nodes (`caddy/config.py`)
   und lädt sie per `POST /load`. Caddy prüft sie und behält bei Fehlern die alte.
3. Schlägt das fehl, bleibt die Änderung gespeichert; der Node zeigt den Fehler und
   „nicht synchron“, bis `POST /api/nodes/{id}/apply` klappt.

Beim Start überträgt der Controller die Config einmal an alle Nodes (mit Wiederholungen,
falls Caddy später startet). Die Controller-Domain (`TESSERACT_CONTROLLER_DOMAIN`) bekommt
immer eine eigene Route, damit sich der Controller nicht aussperrt.

## Zertifizierungsstelle (Phase 2)

- `POST /api/ca/setup` erzeugt Root-CA (ECDSA P-384, 10 Jahre) und Geräte-Zwischenzertifikat
  (3 Jahre). Die Antwort enthält den **mit der Passphrase verschlüsselten Root-Schlüssel** – der
  Controller speichert ihn nicht.
- Der Schlüssel des Zwischenzertifikats liegt mit AES-GCM verschlüsselt in der DB. Der
  Hauptschlüssel kommt aus `TESSERACT_SECRET_KEY` oder wird als `secret.key` im
  Datenverzeichnis angelegt. **Ohne ihn ist die CA nach einem Restore unbrauchbar** – getrennt
  von der Datenbank sichern.
- Geräte bekommen ECDSA-P-256-Zertifikate (EKU clientAuth). Der Schlüssel wird beim Ausstellen
  erzeugt, als `.p12` (3DES/SHA1 für maximale Kompatibilität) mit Passwort ausgeliefert.
  Mit „Zertifikate aufbewahren“ (`device_keep_p12`, Standard) bleibt beides verschlüsselt in der DB,
  sonst wird es nicht gespeichert.
- Der Fingerabdruck (SHA-256 über DER, hex) entspricht Caddys `{http.request.tls.client.fingerprint}`.

| Methode & Pfad | Zweck |
|---|---|
| `GET /api/ca` · `POST /api/ca/setup` · `GET /api/ca/root.pem` | Status, Einrichten, Root-Zertifikat |
| `GET/POST /api/groups` · `PUT/DELETE /api/groups/{id}` | Gruppen (Gruppe `Admin` ist eingebaut) |
| `GET/POST /api/persons` · `GET/PUT/DELETE /api/persons/{id}` | Personen mit Gruppen und Geräten |
| `POST /api/persons/{id}/devices` | Zertifikat direkt ausstellen (liefert die `.p12`) |
| `GET /api/devices` · `POST /api/devices/{id}/revoke` · `GET /api/devices/revoked.csv` | Geräte, sperren, Export |

## Einladungen (Phase 2)

1. Admin: `POST /api/persons/{id}/invites` → Link `https://<controller>/e/<token>`, QR-Code
   (`GET /api/invites/{id}/qr.svg`) und 6-stelliger **Bestätigungscode**, der separat
   (z. B. am Telefon) weitergegeben wird. Token und Code liegen verschlüsselt in der DB,
   gesucht wird über den SHA-256 des Tokens. Gültig 7 Tage (1–30).
2. Gast (öffentlich, ohne Anmeldung): `GET /api/enroll/{token}` zeigt Name, freie Plätze und
   die erreichbaren Dienste; `POST /api/enroll/{token}/register` mit Gerätename, Plattform und
   Code legt eine Anfrage an und liefert ein Geheimnis für die Statusabfrage
   (`X-Enroll-Secret`). 5 falsche Codes sperren die Einladung, zusätzlich Bremse pro IP.
3. Admin: `POST /api/enrollments/{id}/approve` bzw. `/reject`.
4. Gast: `POST /api/enroll/{token}/requests/{id}/certificate` liefert die `.p12` mit
   Einmal-Passwort – **genau einmal**. Danach werden die Freigabelisten neu übertragen.

Die Seite `/e/<token>` ist ohne Anmeldung und ohne Admin-Zertifikat erreichbar.

## Oberfläche nur mit Admin-Zertifikat

- Caddy fragt auf der Controller-Domain immer nach einem Client-Zertifikat
  (`verify_if_given`) und reicht den Fingerabdruck als `X-Tesseract-Client-Fingerprint`
  an den Controller weiter (ein vom Client gesendeter Header wird überschrieben).
- `GET /api/auth/device` erkennt Admin-Geräte (aktive Geräte nicht gesperrter Personen in der
  eingebauten Gruppe `Admin`) – die Login-Seite zeigt „Admin-Gerät erkannt“.
- `PUT /api/settings/admin-access` schaltet den Schutz ein, **aber nur**, wenn die Anfrage
  gerade selbst mit einem Admin-Zertifikat kommt (Schutz vor dem Aussperren). Dann sperrt Caddy
  alles außer den öffentlichen Seiten, und der Controller prüft
  zusätzlich jede angemeldete Anfrage und den Login.
- Notausgang: `tesseract admin mtls off`.

## Nodes mit Agent (Phase 4)

Ablauf und Agent-Seite: [agent.md](agent.md).

| Methode & Pfad | Zweck |
|---|---|
| `POST /api/nodes` | Node mit Agent anlegen → Beitritts-Token + Befehl (braucht die CA) |
| `PUT /api/nodes/{id}` · `DELETE /api/nodes/{id}` | Name/Standort ändern · löschen (nur ohne Hosts, nicht `local`) |
| `POST /api/nodes/{id}/token` | neues Beitritts-Token (z. B. Agent neu aufgesetzt) |
| `POST /api/nodes/{id}/approve` · `/reject` | Beitrittsanfrage bestätigen (signiert die CSR) oder ablehnen |
| `GET /api/nodes/{id}/drift` | Unterschiede laufende Config ↔ Controller (Pfad, vorher, nachher, Host) |
| `POST /api/nodes/{id}/overwrite` · `/accept` | Abweichung überschreiben oder übernehmen |
| `/api/agent/*` | Schnittstelle für den Agent – siehe [agent.md](agent.md#schnittstelle) |

`GET /api/nodes` liefert pro Node `state` (`pending`, `online`, `offline`, `drift`, `error`),
letzten Kontakt, Versionen, Module, Beitrittsstand und Abweichung. Lokale Nodes prüft eine
Hintergrundaufgabe alle 30 s (laufende Config, alle 10 Min. die Module).

## Beobachtbarkeit (Phase 5)

| Methode & Pfad | Zweck |
|---|---|
| `GET /api/logs?q=&filter=&limit=&before_id=&after_id=&from=&to=` | Logs, neueste zuerst; `after_id` für Live; `from`/`to` (ISO) = nur dieses Zeitfenster |
| `GET /api/logs/{id}` · `POST /api/logs/{id}/exclude` | Details (Host, IP heute) · Regeln als Ausnahme am Host |
| `GET /api/stats/security\|traffic\|usage?range=24h\|7d\|30d&node=` | Statistik |
| `GET /api/stats/host\|traffic\|security\|bots\|geo\|countries?from=…&to=…` | Eigener Ausschnitt (ISO, 5 Minuten bis 90 Tage) statt `range`; Vorzeitraum gleich lang direkt davor; Schritte bis 2 h je Minute, bis 8 h je 5 Minuten, sonst stündlich (`step` in Sekunden in der Antwort) |
| `GET /api/stats/person?person_id=&range=…` bzw. `from`/`to` | Statistik einer Person (#53): Verlauf mit Vorzeitraum, Hosts, Geräte (System/Browser aus dem User-Agent), Heatmap, Abgelehnte, Host-Anmeldungen, Standorte |
| `GET /api/stats/me` | Dasselbe für die eigene Person (per Gerätezertifikat angemeldet, auch Rolle „Eigene Dienste“) |
| `GET /api/stats/people?range=7d\|30d&group_id=&inactive_days=30` | Übersicht Personen: aktiv je Tag/Woche, neue Personen und Geräte, ungenutzte, bald ablaufende Zertifikate, Host-Anmeldungen, Ranking |
| `GET /api/audit?kind=admin\|system\|guest\|agent` · `/api/audit/verify` · `/api/audit/export.csv` | Audit-Log, Kettenprüfung, CSV |
| `GET/PUT /api/settings/observability` · `POST …/token` · `GET …/grafana.json` | Logs-Aufbewahrung, Metriken, Token, Dashboard |
| `GET /metrics` | Prometheus (an der Wurzel, Schutz siehe Einstellungen) |
| `GET/PUT /api/settings/notify` · `POST /api/settings/notify/test` | Benachrichtigungen |
| `GET /api/integrations` · `POST /api/integrations/{kind}/test` | Stand der Integrationen, Verbindung prüfen |
| `GET /api/privacy` · `POST /api/privacy/preview` · `/apply` | Datenschutz, siehe [datenschutz.md](datenschutz.md) |

Filtersyntax der Logs: `host:git status:403 status:5xx ip:198.51.100.7 ip:198.51.100.0/24
reason:waf rule:942100 node:pi method:POST device:iphone person:anna country:DE` und freier Text.
Filter: `all`, `denied`, `mtls`, `waf`, `ip`.

## Datenbank & Migrationen

Schema ändern:

1. Modelle in `db/models.py` anpassen.
2. Neue Migration erzeugen (Alembic-Autogenerate gegen eine leere DB) und unter
   `db/migrations/versions/` mit fortlaufender Nummer ablegen; generierte Typen
   `tesseract.db.models.UTCDateTime()` durch `sa.DateTime()` ersetzen.
3. `uv run pytest` – die Tests laufen gegen das migrierte Schema.

Zeitstempel werden als UTC gespeichert und immer zeitzonenbewusst zurückgegeben.

## Konfiguration

Alle Einstellungen kommen aus Umgebungsvariablen oder einer `.env` im Arbeitsverzeichnis.

| Variable | Standard | Bedeutung |
|---|---|---|
| `TESSERACT_HOST` | `127.0.0.1` | Bind-Adresse |
| `TESSERACT_FORWARDED_ALLOW_IPS` | private Netze | Von wem `X-Forwarded-For` übernommen wird (Caddy davor) |
| `TESSERACT_BACKUP_DIR` | `data/backups` | Ordner für lokale Sicherungen |
| `TESSERACT_PORT` | `8000` | Port |
| `TESSERACT_RELOAD` | `false` | Auto-Reload (nur Entwicklung) |
| `TESSERACT_DATA_DIR` | `data` | Persistente Daten (DB, CA, Backups) |
| `TESSERACT_DATABASE_URL` | SQLite in `DATA_DIR` | Andere Datenbank-URL |
| `TESSERACT_STATIC_DIR` | – | Gebautes Frontend; leer = nur API |
| `TESSERACT_CADDY_ADMIN_URL` | `http://caddy:2019` | Caddy-Admin-API des lokalen Nodes |
| `TESSERACT_CADDY_TLS_ADDRESS` | Host der Admin-URL `:443` | HTTPS-Port von Caddy für die Zertifikatsübersicht |
| `TESSERACT_CADDY_ADMIN_LISTEN` | `0.0.0.0:2019` | Admin-Adresse, die in die erzeugte Caddy-Config geschrieben wird |
| `TESSERACT_CONTROLLER_DOMAIN` | – | Domain der Tesseract-Oberfläche (Compose: `TESSERACT_DOMAIN`) |
| `TESSERACT_CONTROLLER_UPSTREAM` | `tesseract:8000` | Wie Caddy den Controller erreicht |
| `TESSERACT_SYNC_ON_START` | `true` | Beim Start die Config an alle Nodes übertragen |
| `TESSERACT_SECRET_KEY` | – | Hauptschlüssel (Base64, 32 Byte); leer = `secret.key` im Datenverzeichnis |
| `TESSERACT_CADDY_WAF_LOG` | – | Pfad im Caddy-Container für WAF-Treffer (Auto-Sperre) |
| `TESSERACT_WAF_LOG_PATH` | – | Pfad, unter dem der Controller dieselbe Datei liest |
| `TESSERACT_CADDY_ACCESS_LOG` | – | Pfad im Caddy-Container für das Zugriffs-Log (Logs, Statistik, Metriken) |
| `TESSERACT_ACCESS_LOG_PATH` | – | Pfad, unter dem der Controller dieselbe Datei liest |
| `TESSERACT_GEOIP_DB` | – | Optionale GeoIP-Datenbank (`.mmdb`, z. B. GeoLite2-Country, DB-IP Lite) |
| `TESSERACT_GEOIP_AUTO` | – | `dbip` = GeoIP-Datenbank (DB-IP Lite) selbst holen und monatlich erneuern, ohne Neustart; `dbip-city` mit Städten, `+asn` zusätzlich Netzbetreiber (z. B. `dbip-city+asn`). Einzige Verbindung nach außen, daher standardmäßig aus |
| `TESSERACT_GEOIP_ASN_DB` | – | Optionale ASN-Datenbank (`.mmdb`, z. B. GeoLite2-ASN) für die Netzbetreiber |
| `TESSERACT_TIMEZONE` | – | Zeitzone des Controllers für Wartungsfenster des Monitors (z. B. `Europe/Berlin`); leer = `TZ`, sonst UTC |
| `TESSERACT_BACKGROUND_TASKS` | `true` | Hintergrundaufgaben (Auto-Sperre, Logs, Prüfung lokaler Nodes, Benachrichtigungen) |
| `TESSERACT_ADMIN_USERNAME` | `admin` | Name des Admins |
| `TESSERACT_AGENT_API_PUBLIC` | `true` | Node-Schnittstelle (`/api/agent/…`, `/install/…`) von `TESSERACT_ADMIN_NETWORKS` ausnehmen; `false` = Nodes auch nur aus diesen Netzen |
| `TESSERACT_ADMIN_NETWORKS` | `0.0.0.0/0,::/0` | Netze (kommagetrennt, CIDR), aus denen die Oberfläche erreichbar ist; sonst bricht Caddy die Verbindung ab. Einladungen, Verlängern, Agent-Schnittstelle, `/metrics` und `/install` bleiben überall erreichbar |
| `TESSERACT_ADMIN_PASSWORD` | – | Admin-Passwort (mind. 12 Zeichen), gilt bei jedem Start; leer = Zufallspasswort im Log |
| `TESSERACT_ADMIN_PASSWORD_FILE` | – | Passwort aus einer Datei (Docker-Secret), hat Vorrang |
| `TESSERACT_DOCKER_HOST` | – | Docker-API des lokalen Nodes für Hosts aus Container-Labels (`tcp://docker-proxy:2375`, `unix:///var/run/docker.sock`) |
| `TESSERACT_LOGS_EXTERNAL` | – | `true` = Log-Ansicht und Statistik aus Loki/VictoriaLogs (gilt bei jedem Start) |
| `TESSERACT_RESTIC_BIN` | `restic` | restic für das Sicherungsziel „Restic“ |
| `TESSERACT_CLOUDFLARE_TOKEN` | – | Cloudflare-Token für DNS-01 (Hosts, Wildcards und die Oberfläche selbst); gilt bei jedem Start, in der Oberfläche gesperrt |
| `TESSERACT_CLOUDFLARE_TOKEN_FILE` | – | Token aus einer Datei (Docker-Secret), hat Vorrang. Der Caddy-Container liest beim allerersten Start nur `TESSERACT_CLOUDFLARE_TOKEN` |
| `TESSERACT_ACME_EMAIL` | – | Let's-Encrypt-E-Mail festlegen (überschreibt die Oberfläche beim Start) |
| `TESSERACT_LOGS_DAYS` | – | Aufbewahrung der Logs festlegen |
| `TESSERACT_INTERNAL_NETWORKS` | – | Interne Netze, kommagetrennt, festlegen |
| `TESSERACT_TRUSTED_PROXIES` | – | Vertrauenswürdige Proxys, kommagetrennt, festlegen |
| `TESSERACT_COOKIE_SECURE` | `true` | Session-Cookie nur über HTTPS |
| `TESSERACT_SESSION_HOURS` | `12` | Session-Dauer ohne „angemeldet bleiben“ |
| `TESSERACT_SESSION_REMEMBER_DAYS` | `30` | Session-Dauer mit „angemeldet bleiben“ |
| `TESSERACT_LOG_LEVEL` | `info` | Log-Level |

## Qualität

```bash
uv run pytest
uv run ruff check .
uv run ruff format .
```

Abhängigkeiten hinzufügen: `uv add <paket>` bzw. `uv add --dev <paket>`.
