# Betrieb

**Deutsch** · [English](en/operations.md)

## Aktualisieren (Upgrade-Pfad)

Tesseract folgt [Semantic Versioning](https://semver.org/lang/de/): Innerhalb einer
Hauptversion (1.x) sind Updates ohne Handarbeit möglich.

```bash
# 1. Vorher sichern (Oberfläche: Einstellungen › Backup › Jetzt sichern) oder:
docker compose exec tesseract tesseract backup create
# 2. Version in der .env anheben (TESSERACT_VERSION=…) oder „latest“ lassen
docker compose pull
docker compose up -d
```

- **Datenbank-Migrationen** laufen beim Start automatisch. Ein Zurück auf eine ältere Version
  geht nur über das Backup von vorher. Sie laufen mit abgeschalteten Fremdschlüsseln
  (SQLite baut Tabellen dabei neu auf) und prüfen danach alle Verweise. Bis 1.35.0 gingen
  dabei Freigaben, Bereiche und Versionen der Hosts verloren – siehe CHANGELOG 1.35.1.
- **Caddy** bekommt nach dem Start sofort wieder die komplette Config vom Controller.
- **Nodes:** zuerst den Controller, dann die Nodes aktualisieren – unter **Nodes** per
  „Aktualisieren“, wenn der Updater läuft ([agent.md](agent.md#nodes-aus-dem-controller-aktualisieren)),
  sonst mit dem dort angezeigten Befehl oder `docker compose pull && docker compose up -d` auf
  jedem Node. Der Controller versteht
  auch ältere Agents (ab 0.1); neue Funktionen (z. B. Logs ab 0.2, automatische
  Zertifikats-Erneuerung ab 0.3) brauchen den neuen Agent.
- Was sich je Version ändert: [CHANGELOG.de.md](../CHANGELOG.de.md).

### `.env` nach einem Update migrieren

Neue Versionen bringen oft neue Variablen und Kommentare in der `.env.example` mit.
`tesseract env migrate` baut die `.env` auf Grundlage der aktuellen Vorlage neu auf und übernimmt
dabei **alle eigenen Werte** – exakt, auch mit Anführungszeichen, `#` oder Leerzeichen:

- In der Vorlage nur auskommentierte Variablen werden aktiviert, wenn du sie gesetzt hattest.
- Neue Variablen kommen mit Standardwert bzw. auskommentiert dazu.
- Variablen, die die Vorlage nicht (mehr) kennt, landen unverändert in einem eigenen Abschnitt
  „Eigene/veraltete Einträge“ am Ende.
- Vorher wird gesichert: `.env.bak-JJJJMMTT-HHMMSS`. Geheimnisse erscheinen in der Ausgabe nie
  im Klartext.

Der Befehl steckt im Image des Controllers, zusammen mit der passenden `.env.example` (ab
Version 1.27). Nichts muss installiert werden – die Schritte genau so auf dem Server ausführen:

**1. In den Ordner wechseln**, in dem `compose.yaml` und `.env` liegen:

```bash
cd /opt/tesseract          # dein Ordner – dort, wo du sonst „docker compose up -d“ ausführst
```

**2. Neue Version holen** – je nachdem, wie du Tesseract betreibst:

```bash
# fertige Images (Quick start):
docker compose pull
# selbst gebaut aus dem Repository:
git pull && docker compose build tesseract
```

**3. Probelauf** – zeigt, welche Werte übernommen werden, was neu und was veraltet ist.
Schreibt nichts:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  tesseract tesseract env migrate /work/.env --dry-run
```

**4. Schreiben** – legt vorher die Sicherung `.env.bak-…` an:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  tesseract tesseract env migrate /work/.env
```

**5. Starten** mit der neuen `.env`:

```bash
docker compose up -d
```

Was der lange Befehl macht – nichts davon musst du anpassen:

| Teil | Bedeutung |
|---|---|
| `docker compose run --rm` | startet einmalig einen Container aus dem Tesseract-Image und löscht ihn danach wieder |
| `--no-deps` | ohne Caddy & Co. – der laufende Stack bleibt unberührt |
| `--user "$(id -u):$(id -g)"` | läuft als du, damit die neue `.env` und die Sicherung dir gehören |
| `-v "$PWD:/work"` | dein aktueller Ordner (`$PWD`) ist im Container unter `/work` zu sehen. `/work` ist **kein** Ordner auf dem Server, nur der Name im Container – deshalb heißt deine `.env` dort `/work/.env` |
| `tesseract tesseract` | erst der Dienst aus `compose.yaml`, dann der Befehl im Container |
| `env migrate /work/.env` | die `.env` migrieren; `--dry-run` = nur anzeigen |

Ohne Docker, direkt im Repository (mit installiertem [uv](https://docs.astral.sh/uv/)):

```bash
cd backend
uv run tesseract env migrate ../.env --dry-run   # Probelauf
uv run tesseract env migrate ../.env             # schreiben
```

Eine andere Vorlage gibt `--example PFAD` an. Mit einer älteren Version als 1.27 kennt das Image
den Befehl noch nicht – erst Schritt 2, dann weiter.

## Sichern und Wiederherstellen

Siehe **Einstellungen › Backup**. Kurz:

- Gesichert werden Datenbank (Hosts, Personen, Geräte, Freigaben, Nodes, Verlauf, Audit-Log)
  und der Hauptschlüssel – verschlüsselt mit deiner Passphrase. Zugriffs-Logs nur auf Wunsch.
- **Nicht** enthalten: Root-Schlüssel der CA (liegt offline), Caddys Let's-Encrypt-Zertifikate
  (holt Caddy neu), die Nodes selbst (bekommen ihre Config vom Controller).
- Monatlich einen **Wiederherstellungstest** machen („Testen“ in der Liste) – er entschlüsselt
  und prüft die Datenbank, ohne etwas zu ändern.

Umzug oder Totalausfall des Controllers:

```bash
# Neuer Server: compose.yaml + .env wie bei der Installation, dann
docker compose up -d tesseract && docker compose stop tesseract
docker compose cp tesseract-20261118-030000.tsbak tesseract:/data/restore.tsbak
docker compose run --rm -e TESSERACT_BACKUP_PASSPHRASE='…' tesseract \
  tesseract backup restore /data/restore.tsbak
docker compose up -d
```

Alternativ in der Oberfläche: **Backup › Aus Datei wiederherstellen**. Die Nodes melden sich
danach wieder (ihre Zertifikate stecken in der Sicherung) und bekommen die Config.

Wer `TESSERACT_SECRET_KEY` nutzt, muss auf dem neuen Server denselben Wert setzen.

### Restic als Ziel

Unter **Backup › Ziele › Restic-Repository** Repository und Passwort eintragen, speichern und
„Verbindung prüfen“ – fehlt das Repository, legt der Controller es an. Jede Sicherung wird ein
Snapshot mit genau einer Datei (Tag `tesseract`); aufgeräumt wird mit
`restic forget --keep-last N --prune` (N = „Aufbewahren“). Restic steckt im Controller-Image.

| Repository | Beispiel | Zugangsdaten (Feld „Umgebung“) |
|---|---|---|
| REST-Server | `rest:https://nas:8000/tesseract` | Nutzer/Passwort in der URL |
| S3 / MinIO | `s3:https://minio.beispiel.de/backups/tesseract` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` |
| Backblaze B2 | `b2:bucket:tesseract` | `B2_ACCOUNT_ID`, `B2_ACCOUNT_KEY` |
| SFTP | `sftp:backup@nas:/restic/tesseract` | SSH-Schlüssel im Volume, siehe unten |
| Verzeichnis | `/data/restic` | – (schützt nicht vor Ausfall des Servers) |

Die Sicherung ist schon mit der Passphrase verschlüsselt, Restic verschlüsselt das Repository
zusätzlich. Deduplizieren kann Restic verschlüsselte Dateien kaum – der Gewinn liegt bei den
vielen Speicherorten und der Aufbewahrung. Wiederherstellen geht wie bei den anderen Zielen
(Liste › Wiederherstellen) oder von Hand:

```bash
restic -r rest:https://nas:8000/tesseract snapshots --tag tesseract
restic -r rest:https://nas:8000/tesseract dump <id> /tesseract-20261120-030000.tsbak > restore.tsbak
```

SFTP braucht einen SSH-Schlüssel ohne Passphrase im Container (`/app/.ssh/id_ed25519` per
Volume, Besitzer `tesseract`) und den Server in `known_hosts`; einfacher ist der REST-Server.

### Git-Spiegel

Zusätzlich zu den Sicherungen kann der Controller die Config lesbar in ein Git-Repository
schreiben (**Backup › Ziele › Git-Spiegel**). Etwa 30 Sekunden nach jeder Änderung entsteht
ein Commit; die Nachricht nennt die Einträge aus dem Audit-Log (wer hat was geändert).

| Datei | Inhalt |
|---|---|
| `hosts/<domain>.json` | Einstellungen pro Host wie im Verlauf |
| `nodes/<name>.caddy.json` | Caddy-Config pro Node, Schlüssel geschwärzt, ohne IP-Sperren |
| `ip-lists.json`, `settings.json` | IP-Listen und Einstellungen ohne Geheimnisse |

Anmeldung per **Token** über HTTPS (GitHub, Gitea, GitLab: Token mit Schreibrecht auf das
Repository) oder per **SSH-Deploy-Key** (privater Schlüssel, z. B. `ssh-keygen -t ed25519`;
den öffentlichen Schlüssel beim Repository mit Schreibrecht eintragen). Beim ersten Kontakt
merkt sich der Controller den Host-Schlüssel des Servers (`/data/git-mirror-known_hosts`).

Der Spiegel ersetzt die Sicherungen nicht: Personen, Geräte und Schlüssel fehlen. Er ist
für Nachvollziehbarkeit gedacht und für den Notfall, eine Caddy-Config von Hand zu laden.
Das Repository sollte trotzdem privat sein – es zeigt Hostnamen, interne Ziele und Netze.

## Zertifizierungsstelle

| Was | Wann | Wie |
|---|---|---|
| Gerät verlängern | Erinnerung 30 und 7 Tage vorher | **Geräte › Verlängern** – neue `.p12`, Freigaben bleiben; oder der Gast selbst über `https://<controller>/v` (abschaltbar) |
| Zwischenzertifikat wechseln | Erinnerung 90/30/7 Tage vorher (gilt 3 Jahre) | **Einstellungen › Zertifizierungsstelle › Wechsel** mit Root-Schlüssel; alte Geräte funktionieren weiter, bis sie verlängert sind |
| Root-CA wechseln | Root läuft ab (10 Jahre), Root-Schlüssel verloren oder kompromittiert, Umzug auf eine vorhandene PKI | **Einstellungen › Zertifizierungsstelle › Wechsel der Root-CA**: neu erzeugen (neuer Root-Schlüssel zum Sichern) oder importieren. Alte Geräte funktionieren weiter, bis sie verlängert sind; Nodes erneuern selbst. Das neue Root-Zertifikat dort installieren, wo das alte als vertrauenswürdig hinterlegt ist |
| Node-Zertifikat | gilt 2 Jahre | erneuert der Agent ab 60 Tage vorher selbst |

## Überwachen

- **Übersicht** zeigt Nodes, Abweichungen, Beitrittsanfragen.
- **Benachrichtigungen** melden u. a. Node offline, fehlgeschlagene Übertragung oder
  Sicherung, Abweichungen, Ablauf von Zertifikaten.
- **Prometheus:** `/metrics` (Einstellungen › Metriken), Grafana-Dashboards zum Herunterladen
  oder fertig eingerichtet im Compose-Stack, siehe [Grafana](#grafana).
- **Loki oder VictoriaLogs (optional):** für lange Aufbewahrung der Zugriffs- und WAF-Logs,
  siehe unten.
- **Audit-Log:** Prüfung der Prüfsummenkette oben auf der Seite.
- **Integrationen:** Einstellungen › Integrationen zeigt, ob die angebundenen Dienste erreichbar sind.

### Logs in Loki

Die Log-Ansicht und die Statistik nutzen die eigene Datenbank (Aufbewahrung: Einstellungen ›
Metriken, Standard 14 Tage). Für längere Aufbewahrung oder Auswertung in Grafana schickt der
Controller jeden Eintrag zusätzlich an Loki.

```bash
# in der .env
TESSERACT_LOKI_URL=http://loki:3100
TESSERACT_LOKI_KIND=loki
LOKI_RETENTION=2160h   # 90 Tage, optional

docker compose --profile loki up -d
```

Ein vorhandenes Loki trägt man stattdessen unter Einstellungen › Metriken › Log-Speicher ein (optional
mit Mandant `X-Scope-OrgID`). Ist Loki nicht erreichbar, puffert der Controller bis zu 50 000
Einträge im Speicher und sendet sie nach.

In Grafana Loki als Datenquelle hinzufügen (`http://loki:3100`, dazu Grafana ins Netz
`internal` des Stacks hängen oder den Port 3100 in `compose.yaml` freigeben). Beispiele:

```logql
{job="tesseract", reason="waf"} | json
sum by (host) (count_over_time({job="tesseract"} | json | status >= 500 [5m]))
{job="tesseract"} | json | ip="198.51.100.7"
```

### Logs in VictoriaLogs

Statt Loki geht auch VictoriaLogs (weniger Speicher und RAM, eigene Abfragesprache LogsQL).
Der Controller schickt dieselben Einträge über die JSON-Lines-Schnittstelle
(`/insert/jsonline`); `job`, `node`, `host` und `reason` sind Stream-Felder, alle anderen Werte
(`status`, `ip`, `country`, `waf_rules` …) einzelne Felder.

```bash
# in der .env
TESSERACT_LOKI_URL=http://victorialogs:9428
TESSERACT_LOKI_KIND=victorialogs
VICTORIALOGS_RETENTION=90d   # optional

docker compose --profile victorialogs up -d
```

Oder unter Einstellungen › Metriken › Log-Speicher „VictoriaLogs“ wählen und die URL
eintragen; Mandant als `AccountID` oder `AccountID:ProjectID`. In Grafana mit dem Plugin
„VictoriaLogs“, oder direkt in der eingebauten Oberfläche unter `/select/vmui`. Beispiele:

```logsql
{job="tesseract", reason="waf"}
{job="tesseract"} status:>=500 | stats by (host) count()
{job="tesseract"} ip:="198.51.100.7"
```

### Grafana

Fertige Dashboards liegen im Repository unter `docker/grafana/dashboards/`:

| Datei | Datenquelle | Inhalt |
|---|---|---|
| `tesseract-metriken.json` | Prometheus | Nodes und Versionen, Anfragen, Abgelehnte nach Grund, Antwortzeit p95, 5xx, WAF, Daten, Wege (Sankey), Ablauf der Zertifikate |
| `tesseract-loki.json` | Loki | Anfragen je Host, Abgelehnte nach Grund, Antwortzeit p95, 5xx, Wege (Sankey), WAF-Regeln, Länder, Top-IPs, Netzbetreiber, abgelehnte Anfragen als Logs |
| `tesseract-victorialogs.json` | VictoriaLogs | wie Loki, mit LogsQL |

Alle Dashboards wählen die Datenquelle über die Variable **Datenquelle** (keine fest
eingetragenen UIDs) und filtern nach **Node** und **Host**. Unter Einstellungen › Metriken
lädt man genau diese Dateien herunter (Metriken oben rechts, Loki/VictoriaLogs beim
Log-Speicher) – ein Test stellt sicher, dass Download und Repository gleich sind.

**Wege der Anfragen (Sankey):** zeigt, woher Anfragen kommen, zu welchem Host sie gehen und
was mit ihnen passiert. Herkunft ist „Zertifikat“ (Gerät mit Client-Zertifikat), der Name des
ersten passenden Netzes aus Einstellungen › Integrationen › Netze (z. B. „Heimnetz“, „VPN“),
„LAN“ für sonstige private Adressen oder „Internet“. Ergebnis ist „durchgelassen“ oder der Grund
der Ablehnung (WAF, mTLS, IP, …). Die Herkunft steht dafür als Feld `origin` in jedem Eintrag
für Loki/VictoriaLogs und als Label `origin` an `tesseract_requests_total`. Das Panel braucht
das Plugin `netsage-sankey-panel`.

**Grafana im Compose-Stack** (Profil `grafana`): Datenquellen und Dashboards sind per
Provisioning eingerichtet (`docker/grafana/provisioning/`), die Plugins für Sankey und
VictoriaLogs werden beim Start installiert.

```bash
# in der .env (optional)
GRAFANA_ADMIN_PASSWORD=…                    # sonst admin/admin, Grafana fragt nach einem neuen
GRAFANA_PROMETHEUS_URL=http://prometheus:9090

docker compose --profile grafana --profile victorialogs up -d
```

Erreichbar macht man Grafana am besten über Tesseract selbst: einen Host mit Ziel
`http://grafana:3000` anlegen, z. B. mit „Nur mit Zertifikat“. Alternativ den Port in
`compose.yaml` freigeben. Prometheus gehört nicht zum Stack; die Datenquelle zeigt auf
`GRAFANA_PROMETHEUS_URL`. Die Dashboards im Ordner „Tesseract“ lassen sich in Grafana nicht
überschreiben – für eigene Änderungen eine Kopie speichern.

Eigenes Grafana: die JSON-Dateien importieren (Dashboards › Neu › Importieren) und die
Plugins `netsage-sankey-panel` bzw. `victoriametrics-logs-datasource` installieren.

### Log-Ansicht und Statistik aus Loki/VictoriaLogs

Unter **Einstellungen › Metriken › Log-Speicher** „Log-Ansicht und Statistik aus … lesen“
einschalten (oder `TESSERACT_LOGS_EXTERNAL=true`). Dann fragen Suche, Live-Ansicht, Details und
Statistik den Log-Speicher – so weit zurück, wie er aufbewahrt (Loki: `LOKI_RETENTION`,
VictoriaLogs: `VICTORIALOGS_RETENTION`). Die eigene Datenbank sammelt weiter; sie braucht der
Controller für Auto-Sperre, Benachrichtigungen und „zuletzt gesehen“ der Geräte.

- Suche: dieselbe Syntax wie sonst, übersetzt nach LogQL bzw. LogsQL. Bei VictoriaLogs gehen
  IP-Netze nur für IPv4 (`ip:198.51.100.0/24`).
- Loki begrenzt eine Abfrage auf 30 Tage (`max_query_length`) – länger zurück blättern geht
  über „Ältere laden“.
- Kennzahlen sind Aggregat-Abfragen (`sum by … count_over_time` bzw. `| stats by …`); Mediane
  und p95 rechnet der Log-Speicher, sie können leicht von SQLite abweichen.
- Nachträglich auf einmal eingespielte alte Logs zeigt Loki erst, wenn der Ingester sie
  geschrieben hat (`query_ingesters_within`, Standard 3 Stunden); im laufenden Betrieb fällt
  das nicht auf.

## Wartungsmodus

Ein Host (oder mehrere, ausgewählt in der Host-Liste) lässt sich in Wartung setzen: Kopf der
Host-Seite › **Wartung …**. Besucher bekommen dann statt des Dienstes eine Wartungsseite mit
Status `503`, `Retry-After` (Ende der Wartung, sonst 10 Minuten) und `Cache-Control: no-store` –
Suchmaschinen und Monitore werten das als vorübergehend.

- **Wann:** sofort oder geplant mit Beginn und optionalem Ende. Ohne Ende läuft die Wartung, bis
  sie jemand beendet. Der Controller prüft alle 20 Sekunden, ob eine Wartung beginnt oder endet,
  und überträgt die Konfiguration. **Agent-Nodes brauchen dafür den Controller:** ist er zum
  geplanten Zeitpunkt nicht erreichbar, beginnt bzw. endet die Wartung erst, wenn er wieder läuft.
- **Bereich:** ganzer Host oder nur bestimmte Pfade (z. B. `/admin/*`). Nur eine Wartung für den
  ganzen Host zählt für Uptime-Monitor und Statusseite.
- **Ausnahmen** erreichen den Dienst weiter: Geräte mit Zugriff auf Tesseract (Admin-Geräte,
  Standard), freigegebene Geräte des Hosts, interne Netze, IP-Listen und Pfade ohne Wartung
  (z. B. `/api/health`). Für die Geräte-Ausnahmen fragt der Host ein Client-Zertifikat an, ohne es
  zu verlangen – Besucher ohne Zertifikat merken davon nichts.
- **Wartungsseite:** eine Vorlage (Einstellungen › Wartungsseiten, drei sind vorhanden) oder eine
  eigene Seite für den Host. Einfach (Titel, Markdown-Text, Logo, Farbe, hell/dunkel, Countdown,
  Link zur Statusseite) oder eigenes HTML. Platzhalter `{{host}}`, `{{ende}}`, `{{grund}}`,
  `{{kontakt}}`, `{{status}}`, im HTML dazu `{{countdown}}` und `{{datei:NAME}}`. Mit englischer
  Fassung bekommen Browser, die nicht Deutsch bevorzugen, die englische Seite.
- **Sicherheit der Seite:** Logo und Dateien werden als `data:`-Adressen in die Seite eingebettet
  (zusammen höchstens 1 MB). Die Seite läuft mit einer strengen Content-Security-Policy: keine
  externen Inhalte, keine Formulare, nur das eigene Countdown-Skript. Eigene `<script>`-Blöcke im
  HTML führt der Browser deshalb nicht aus. Die Vorschau im Editor gilt mit derselben Policy.
- **Uptime-Monitor:** prüft Hosts in Wartung nicht, meldet keinen Ausfall und schließt einen
  offenen Vorfall ohne Benachrichtigung. Die öffentliche Statusseite zeigt „Wartung“, auch eine
  geplante Wartung mit Zeitraum.
- **Benachrichtigungen** „Wartung begonnen“ und „Wartung beendet“ gibt es, sie sind aber anfangs
  keinem Kanal zugeordnet (Einstellungen › Benachrichtigungen).
- **Audit-Log:** Planen, Beginn, Ende, Absagen sowie Änderungen an Vorlagen.

In Logs und Statistik erscheinen Antworten der Wartungsseite mit dem Grund „Wartung“.

## Wartungsfenster im Uptime-Monitor

Für Dienste, die regelmäßig kurz weg sind (z. B. Nextcloud fährt jede Nacht für das Backup
herunter), gibt es pro Host **Wartungsfenster**: Host › Allgemein › Überwachung.

- **Wiederkehrend:** an ausgewählten Wochentagen (keiner gewählt = täglich) von–bis. Ist „bis“
  nicht später als „von“, endet das Fenster am Folgetag (23:30–01:00). Der Wochentag ist der des
  Beginns: „So 23:30–01:00“ gilt in der Nacht von Sonntag auf Montag.
- **Einmalig:** Datum und Uhrzeit von–bis, höchstens 31 Tage, z. B. für ein Update.
- **Notiz** (z. B. „Nextcloud-Backup“) erscheint in Betrieb, Host-Liste und Host-Seite.
- **Nachfrist:** so viele Minuten nach dem Ende gilt das Fenster noch (0–120).

Im Fenster prüft der Monitor weiter. Ist der Dienst erreichbar, zählt das normal. Fällt er aus,
gibt es **keine Benachrichtigung und keinen Vorfall**, der Stand heißt „Wartung“ und die Prüfung
zählt nicht gegen die Verfügbarkeit (Statistik › Betrieb, Statusseite). **Ist der Dienst nach dem
Fenster samt Nachfrist noch nicht erreichbar**, meldet der Monitor nach zwei Fehlschlägen wie
sonst „Dienst nicht erreichbar“. Ein Ausfall, der schon vor dem Fenster begann, bleibt offen.

**Zeitzone:** Fenster gelten in der Ortszeit des Controllers: `TESSERACT_TIMEZONE` (z. B.
`Europe/Berlin`), sonst `TZ`, sonst UTC. Die Host-Seite zeigt die Zeitzone. Bei der Zeitumstellung
bleibt das Fenster bei seiner Ortszeit (täglich 00:00–00:45 bleibt 00:00–00:45). Ein Fenster, das
die Umstellung umfasst, ist entsprechend eine Stunde kürzer oder länger.

Der **Wartungsmodus** (siehe oben) unterdrückt die Meldungen ebenfalls; er prüft den Host gar nicht.
Fenster für die Verbindung der Nodes gibt es noch nicht.

Änderungen an den Fenstern landen wie jede Host-Änderung im Audit-Log und im Verlauf des Hosts.

## DNS-Einträge automatisch (Cloudflare)

Unter **Einstellungen › Integrationen › DNS-Einträge** pro Domain festlegen, wie neue Hosts
eingetragen werden:

| Art | Wert | Typischer Fall |
|---|---|---|
| CNAME | ein Name, z. B. `home.beispiel.de` | Heimnetz mit DDNS: alle Hosts zeigen auf den DDNS-Namen |
| A / AAAA | öffentliche IPs des Nodes (Nodes › Bearbeiten) oder eigene | Server mit fester IP; AAAA für IPv6 |

Beim Anlegen oder Bearbeiten eines Hosts dann „DNS-Eintrag bei Cloudflare › Automatisch
anlegen“. Art, Ziel und Proxy lassen sich pro Host ändern. Tesseract legt den Eintrag an, bevor
es die Config an Caddy überträgt (damit Let's Encrypt den Namen findet), ändert ihn mit dem Host
und löscht ihn mit dem Host. Entwürfe bekommen noch keinen Eintrag.

- Nur Einträge, die Tesseract selbst angelegt hat (Kommentar „Tesseract: <domain>“), werden
  geändert oder gelöscht. Gibt es den Namen schon mit anderem Wert, meldet Tesseract das und
  lässt ihn stehen; hat er bereits den gewünschten Wert, wird er übernommen.
- Schlägt etwas fehl, bleibt der Host trotzdem gespeichert; der Fehler steht beim Host, erneutes
  Speichern versucht es noch einmal.
- Über den Cloudflare-Proxy (orange Wolke) gehen weder Client-Zertifikate (mTLS) noch „Nur aus
  internen Netzen“ – Tesseract lehnt die Kombination ab.
- Der Token braucht „Zone › Zone › Lesen“ und „Zone › DNS › Bearbeiten“ – dieselben Rechte wie
  für DNS-01. „Zugriff prüfen“ in den Einstellungen testet das.

### Eintrag für die Tesseract-Domain (Nodes)

Nodes außerhalb des Heimnetzes erreichen den Controller nur, wenn `TESSERACT_DOMAIN` öffentlich
auflöst. Unter **Einstellungen › Integrationen › DNS-Einträge › Tesseract-Domain für die Nodes**
legt Tesseract dafür einen CNAME (Standard: Ziel der Domain, z. B. der DDNS-Name) oder A/AAAA
(Standard: öffentliche IPs des lokalen Nodes) an. Nie über den Cloudflare-Proxy – die Nodes
melden sich mit eigenem Zertifikat. Der Eintrag wird beim Start und bei neuen IPs des lokalen
Nodes nachgezogen.

Zusammen mit `TESSERACT_ADMIN_NETWORKS` ergibt das: Die Oberfläche ist nur aus dem Heimnetz
erreichbar, die Nodes melden sich trotzdem von überall (`TESSERACT_AGENT_API_PUBLIC=true`,
Standard). Ändern sich die öffentlichen IPs eines Nodes (Nodes › Bearbeiten), zieht Tesseract
auch die A/AAAA-Einträge der Hosts darauf nach.

## Hosts aus Docker-Labels

Container mit dem Label `tesseract.domain` werden zu Proxy-Hosts:

```yaml
services:
  navidrome:
    image: deluan/navidrome
    networks: [tesseract_internal]   # Caddy muss den Container erreichen
    labels:
      tesseract.domain: "musik.beispiel.de"
      tesseract.port: "4533"          # entfällt bei genau einem Port
      tesseract.access: "mtls"        # public | mtls
      tesseract.grants: "Familie"     # vorhandene Gruppen/Personen
      tesseract.waf: "block"          # off | detect | block
```

Weitere Labels: `tesseract.scheme` (http/https), `tesseract.upstream` (Ziel-Adresse, Standard
ist der Container-Name), `tesseract.internal` (true/false), `tesseract.tls` (http/dns),
`tesseract.robots` (off/allow/deny/deny-ai, robots.txt von Caddy), `tesseract.bot` (true/false,
Bot-Schutz mit Anubis),
`tesseract.enable` (false = überspringen).

Einrichten auf dem Controller-Server:

```bash
# .env
TESSERACT_DOCKER_HOST=tcp://docker-proxy:2375
docker compose --profile docker up -d
```

Der Socket-Proxy gibt nur die Container-Liste frei (Nur-Lese). Danach unter **Einstellungen ›
Integrationen › Docker-Labels** einschalten. Auf Agent-Nodes `TESSERACT_AGENT_DOCKER_HOST`
setzen (ebenfalls am besten auf einen Socket-Proxy); der Agent meldet die Container mit jedem
Status.

Regeln: Neue Hosts sind Entwürfe, bis du sie überträgst (oder „Neue Hosts direkt übertragen“).
Ändern sich die Labels, gelten sie; andere Felder stellst du in der Oberfläche ein. Gestoppte
oder entfernte Container schalten ihren Host ab, ein wieder laufender Container schaltet ihn
wieder an. Domains manuell angelegter Hosts werden nicht übernommen.

## Notausgänge (nur auf dem Controller)

```bash
docker compose exec tesseract tesseract admin reset      # neues Zufallspasswort
docker compose exec tesseract tesseract admin mtls off   # Oberfläche ohne Admin-Zertifikat
docker compose exec tesseract tesseract admin password-login on   # Passwort wieder erlauben (SSO weg)
```

Mit `TESSERACT_ADMIN_PASSWORD` in der `.env` gilt beim nächsten Start wieder dieses Passwort.
