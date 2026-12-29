# Changelog

[English](CHANGELOG.md) · **Deutsch**

Alle wichtigen Änderungen. Format nach [Keep a Changelog](https://keepachangelog.com/de/),
Versionen nach [Semantic Versioning](https://semver.org/lang/de/). Upgrade-Hinweise:
[docs/operations.md](docs/operations.md#aktualisieren-upgrade-pfad).

## [Unveröffentlicht]

### Hinzugefügt
- **Changelog auf Englisch** (`CHANGELOG.md`), die deutsche Fassung heißt jetzt `CHANGELOG.de.md`. Die
  Release-Notizen auf GitHub enthalten beide Sprachen.
- Die README weist gleich am Anfang darauf hin, dass Tesseract mithilfe von KI (Claude Code) entstanden ist.

## [1.50.1] – 2026-12-29

### Hinzugefügt
- **Dokumentation auf Englisch** unter `docs/en/`, mit Umschalter auf jeder Seite. Roadmap, Changelog und
  der alte Audit-Bericht bleiben deutsch.
- `node scripts/docs.mjs` prüft beide Fassungen, interne Links und Sprungmarken, auch in der CI.

### Geändert
- **README auf Englisch und Deutsch**, kürzer und auf aktuellem Stand, mit Vergleich, optionalen
  Diensten und neuen Screenshots in beiden Sprachen. Entwicklungsdetails stehen jetzt in
  `docs/contributing.md`.
- Deutsche Dokumentation auf den aktuellen Stand gebracht, u. a. Architektur, Aufbewahrung der
  Geräteschlüssel und Wechsel der Root-CA. `.env.example` nennt das Profil `grafana`.

### Behoben
- Englische Oberfläche: Filter in Logs, Karte und Audit-Log, Schutz in der Hostliste und Angriffsarten
  in der Statistik waren noch deutsch.

## [1.50.0] – 2026-12-29

### Hinzugefügt
- **Einstellungen › Datenschutz:** Checkliste, was Tesseract an personenbezogenen Daten speichert und
  wie lange. „Empfohlene Einstellungen anwenden“ zeigt erst eine Vorschau mit der Zahl betroffener
  Einträge und löscht nur nach Bestätigung. Nach dem Update ändert sich nichts von selbst. Kein
  Ersatz für eine Rechtsberatung.
- Neu einstellbar, auch für vorhandene Daten: IP-Adressen nach einer Frist kürzen, Parameter in
  Adressen maskieren, Besucher ohne Adresse zählen, Fristen für Audit-Log und Log-Dateien von Caddy,
  gekürzte Adressen für den externen Log-Speicher.
- **Auskunft und Löschen je Person** (Nutzer › Person): alle Daten als JSON oder CSV; „Mit allen
  Spuren löschen“ ersetzt den Namen auch im Audit-Log durch ein Pseudonym.

### Geändert
- Das Audit-Log lässt sich mit einer Frist versehen. Die Prüfsummenkette bleibt dabei prüfbar.

## [1.49.0] – 2026-12-29

### Hinzugefügt
- **Stand der Integrationen:** Gotenberg, Anubis, Authelia, Loki/VictoriaLogs und Cloudflare zeigen
  direkt an ihrer Karte, ob sie erreichbar sind – mit Grund und nächstem Schritt, z. B. „Name nicht
  gefunden – ist das Compose-Profil eingeschaltet?“. Geprüft wird nach dem Speichern, beim Öffnen
  der Seite und auf Knopfdruck, auch mit einer noch nicht gespeicherten Adresse.
- Gotenberg, Anubis und Authelia werden von jedem Node aus geprüft, dessen Hosts sie nutzen (auf
  weiteren Nodes ab Agent 1.49). Tesseract erkennt, wenn unter der Adresse ein anderer Dienst läuft.
- Docker-Labels und IP-Listen zeigen ihren letzten Abgleich im selben Stil.

## [1.48.0] – 2026-12-29

### Hinzugefügt
- **Port-Übersicht** (Proxy-Hosts › Ports): belegte Ports je Server mit Suche. Tesseract schlägt
  einen freien Port vor und prüft kurz, ob dort schon etwas antwortet. Ports für andere Dienste
  lassen sich mit Notiz reservieren; mit Docker-Anbindung zählen auch veröffentlichte Ports der
  Container (Agent-Nodes ab Agent 1.48).
- **Warnung bei doppelt genutztem Port:** Beim Anlegen und Bearbeiten eines Hosts zeigt „Port noch
  frei“, welcher Host dieselbe Adresse mit demselben Port nutzt, und bietet den nächsten freien an.

## [1.47.1] – 2026-12-29

### Behoben
- **Keine großen Lücken mehr** auf der Übersicht und unter Einstellungen › Allgemein: Die Karten
  stehen in unabhängigen Spalten (höchstens drei), das Diagramm „Verkehr“ füllt die Höhe neben
  „Dienste“, und „Letzte Ereignisse“ zeigt sechs Einträge – alle weiteren stehen im Audit-Log.

## [1.47.0] – 2026-12-29

### Hinzugefügt
- **Hostliste sortieren:** Ein Klick auf den Spaltenkopf sortiert nach Domain, Ziel, Node, Zugriff,
  Anfragen oder Status, ein zweiter kehrt die Richtung um. IP-Adressen und Ports zählen nach
  Zahlenwert. Die Auswahl bleibt im Browser gespeichert; auf dem Handy über „Sortieren nach“.
- Die Hostliste kennzeichnet Dienste, die laut Uptime-Monitor nicht erreichbar sind.

## [1.46.2] – 2026-12-28

### Geändert
- **Verständliche Fehler bei E-Mail-Benachrichtigungen** statt „email: timed out“: Die Meldung
  sagt, ob der Mailserver nicht erreichbar ist, die Verschlüsselung nicht zum Port passt oder die
  Anmeldung abgelehnt wurde, und was zu prüfen ist.
- Beim Wechsel der Verschlüsselung stellt sich der übliche Port mit um (587, 465, 25).

## [1.46.1] – 2026-12-28

### Behoben
- **Interne Netze gingen nach einem Neustart oder Update verloren**, wenn
  `TESSERACT_INTERNAL_NETWORKS=` ohne Wert in der `.env` stand. Leere Werte legen jetzt nichts mehr
  fest; ebenso bei Proxys, ACME-E-Mail und Log-Aufbewahrung.

### Geändert
- Über die `.env` festgelegte interne Netze und Proxys sind in der Oberfläche gesperrt, mit Hinweis
  auf die Variable – bisher verschwanden Änderungen beim nächsten Start.

## [1.46.0] – 2026-12-28

### Hinzugefügt
- **Wer fragt an?** Neuer Reiter Statistik › Absender und Abschnitt in der Statistik jedes Hosts:
  Anfragen nach Art (Browser, Apps, KI, Suchmaschinen, SEO, Linkvorschau, Überwachung, Scanner,
  Browser aus Rechenzentren …), nach Dienst (z. B. GPTBot, ClaudeBot, Googlebot) und nach Firma bzw.
  Netzbetreiber, dazu die häufigsten Adressen. Gilt auch für ältere Einträge.
- **IP-Listen für die Einordnung** (Einstellungen › Integrationen, einzeln einschaltbar, täglich
  erneuert): veröffentlichte Adressen von Google, Bing, Apple, DuckDuckGo, OpenAI, Perplexity und
  Common Crawl prüfen, ob ein Bot echt ist; Spamhaus DROP, FireHOL Level 1, Blocklist.de und
  Tor-Ausgänge kennzeichnen auffällige Adressen; eine Liste der Rechenzentren erkennt Server und
  VPNs. Gesperrt wird dadurch nichts.

## [1.45.0] – 2026-12-28

### Hinzugefügt
- **Vorschaubild je Host** (Host › Allgemein): Ein optionaler Dienst (Gotenberg, Compose-Profil
  `preview`) nimmt das Ziel täglich und auf Knopfdruck auf; auf weiteren Nodes macht das der Agent.
  Einschalten unter Einstellungen › Integrationen › Vorschaubilder ([Anleitung](docs/deployment.md)).
- Neue Dienste und Netze in `compose.yaml` und der Node-Vorlage – für Vorschaubilder auf
  bestehenden Installationen die Dateien übernehmen.

## [1.44.0] – 2026-12-28

### Hinzugefügt
- **Hosts direkt öffnen:** Ein Symbol neben der Domain öffnet den Dienst in einem neuen Tab – in der
  Hostliste, in der Übersicht unter „Dienste“ und im Kopf der Host-Seiten.
- **Notizen zu Hosts:** Kurze Stichpunkte unter Host › Allgemein, sofort gespeichert, ohne neue
  Version und ohne Übertragung an Caddy. Die Hostliste zeigt sie als Symbol mit Tooltip, die Suche
  findet sie.

## [1.43.1] – 2026-12-28

### Behoben
- **„Node getrennt“, obwohl der Node online ist:** Bekam der Agent beim Neustart des Controllers
  eine Antwort ohne JSON, endete seine Config-Schleife still. Er meldete weiter seinen Status
  (online), holte aber keine Config und keine Prüfungen mehr ab. Die Schleifen fangen jetzt jeden
  Fehler ab und versuchen es erneut.
- **Uptime-Monitor:** Liefert ein verbundener Node keine Prüfergebnisse, bleibt der alte Stand
  „nicht erreichbar – Node getrennt“ nicht mehr stehen. Die Übersicht zeigt stattdessen einen
  Hinweis je Node („Überwachung auf … gestört“).
- Host › Verlauf: Hosts ohne gespeicherte Version zeigen einen Hinweis statt einer leeren Karte.
- Knopf „Wartung“ ohne Auslassungspunkte; abgeschnittene Zustände unter Statistik › Betrieb
  stehen vollständig im Tooltip.

**Hinweis:** Den Agent auf betroffenen Nodes einmal aktualisieren oder neu starten.

## [1.43.0] – 2026-12-10

### Hinzugefügt
- **Mehr Statistik zu Personen** ([#53](https://github.com/HiCubeBot/tesseract/issues/53)):
  - Neuer Reiter **Nutzer › Person › Statistik**: Anfragen und Daten über die Zeit mit
    Vorzeitraum (Ausschnitt aufziehbar wie bei Host › Statistik), genutzte Dienste mit Anteil und
    zuletzt genutzt, Geräte im Vergleich mit System und Browser bzw. App aus dem User-Agent,
    Heatmap Wochentag × Uhrzeit, Abgelehnte nach Grund, Host-Anmeldungen (Erfolg, Fehlversuche,
    Faktoren) und Standorte.
  - **Mein Zugang** zeigt dieselbe Statistik für die eigene Person (auch Rolle „Eigene Dienste“).
  - **Statistik › Nutzung** erweitert: aktive Personen je Tag und Woche, neue Personen und
    Geräte, ungenutzt seit 14/30/90 Tagen (zum Aufräumen), bald ablaufende Zertifikate mit
    letzter Nutzung, Host-Anmeldungen, Ranking nach Anfragen bzw. Daten, Filter nach Gruppe.
  - Funktioniert mit SQLite, Loki und VictoriaLogs. API: `/api/stats/person`, `/api/stats/me`,
    `/api/stats/people`.
  - Log-Suche: `person:anna` (bzw. `person:"Anna Muster"`).

## [1.42.0] – 2026-12-10

### Hinzugefügt
- **Standorte und auffällige Ortswechsel** ([#52](https://github.com/HiCubeBot/tesseract/issues/52)):
  - Neuer Tab **Nutzer › Person › Standorte**: Karte, Orte mit Netzbetreiber und Geräten,
    Verlauf je Gerät, IP-Adresse und Stunde (mit Link zu den Logs dieser Stunde), Warnungen.
  - Erfasst beim Einlesen der Zugriffs-Logs (Geräte mit Zertifikat) und bei der
    Host-Anmeldung (Personen ohne Zertifikat) – mit SQLite, Loki und VictoriaLogs.
  - Erkennung: unmöglicher Ortswechsel (> 900 km/h, einstellbar; Toleranz für Mobilfunk und
    VPN), gleichzeitige Nutzung eines Geräts, neues Land, neuer Netzbetreiber, Zugriff aus einem
    Rechenzentrum. Bekannte Netze und private Adressen zählen nie.
  - Reaktion je Regel: aus, nur anzeigen, benachrichtigen (neues Ereignis „Auffälliger
    Standortwechsel“) oder **Gerät vorläufig sperren** – das Zertifikat bleibt gültig, Caddy
    lässt das Gerät bis zur Freigabe nicht durch, Host-Anmeldungen der Person enden.
  - „Bekannt“ (Land bzw. Netzbetreiber gilt X Tage als normal) und „Erledigt“; alles im
    Audit-Log. Offene Warnungen und vorläufig gesperrte Geräte stehen unter Nutzer.
  - Einstellungen › Allgemein › Standorte; abschalten löscht alle Standortdaten. Aufbewahrung
    wie die Logs. Doku mit Datenschutz-Abschnitt: [docs/standorte.md](docs/standorte.md).

### Upgrade
- Nach dem Update ist die Erfassung an und jede Regel steht auf „nur anzeigen“ – es wird nichts
  gesperrt und nichts gemeldet, bis du das unter Einstellungen › Allgemein › Standorte änderst.

## [1.41.0] – 2026-12-10

### Hinzugefügt
- **Zeitraum im Diagramm aufziehen** ([#51](https://github.com/HiCubeBot/tesseract/issues/51)):
  - In den Linien- und Säulendiagrammen von Host › Statistik, Statistik › Verkehr, Sicherheit
    und Bot-Schutz einen Zeitraum mit gedrückter Maustaste aufziehen, wie in Grafana. Auf
    Touch-Geräten lang drücken und ziehen oder mit zwei Fingern aufspannen.
  - Der Ausschnitt gilt für die ganze Seite (Kennzahlen, Herkunft, Pfade, Abgelehnte) und steht
    als Chip neben 24 Stunden, 7 Tage, 30 Tage („Sa 19:00 – 21:00 ✕“), mit **Zurück** und
    **Herauszoomen**.
  - Feinere Schritte bei kurzen Ausschnitten: bis 2 Stunden je Minute, bis 8 Stunden je
    5 Minuten.
  - Zeitraum in der URL (`?from=…&to=…`) zum Teilen.
  - Klick auf einen Balken bzw. Punkt öffnet die Logs aus genau diesem Zeitfenster; die
    Logs-Seite zeigt das Fenster als Chip.
  - API: `/api/stats/{host,traffic,security,bots,geo,countries}` und `/api/logs` nehmen `from`
    und `to` an, für SQLite, Loki und VictoriaLogs. Der Vorzeitraum ist gleich lang und liegt
    direkt davor.

### Behoben
- SQLite: Zeitreihen wurden pro Sekunde statt pro Stunde gruppiert (Kommazahl-Division); die
  Ergebnisse stimmten, die Abfragen waren aber unnötig groß.
- Loki: Zeitreihen sind jetzt an der Schrittweite ausgerichtet (nicht nur an der vollen Stunde).

## [1.40.0] – 2026-12-10

### Hinzugefügt
- **Wartungsfenster im Uptime-Monitor** ([#54](https://github.com/HiCubeBot/tesseract/issues/54)):
  - Pro Host unter Allgemein › Überwachung: wiederkehrende Fenster (täglich oder an bestimmten
    Wochentagen, auch über Mitternacht wie 23:30–01:00) und einmalige Fenster mit Datum, je mit
    Notiz, dazu eine optionale Nachfrist in Minuten.
  - Im Fenster prüft der Monitor weiter, meldet aber nichts. Ein Ausfall zählt als „Wartung“,
    nicht als Vorfall, und nicht gegen die Verfügbarkeit (Statistik › Betrieb, Statusseite).
  - Ist der Dienst nach dem Fenster (samt Nachfrist) noch nicht erreichbar, kommt die Meldung
    wie sonst.
  - Zeiten gelten in der Zeitzone des Controllers, neu: `TESSERACT_TIMEZONE` (sonst `TZ`, sonst
    UTC). Bei der Zeitumstellung bleibt ein Fenster bei seiner Ortszeit.
  - Host-Liste („Wartung bis 00:45“), Statistik › Betrieb und Statusseite zeigen das laufende
    Fenster, die Host-Seite die nächsten Fenster. Änderungen stehen im Audit-Log und im Verlauf.
  - Der Wartungsmodus aus #48 unterdrückt die Meldungen wie bisher.
  - Details: [docs/operations.md](docs/operations.md#wartungsfenster-im-uptime-monitor).

### Hinweis
- Datenbank-Migration `0039` (Spalten `monitor_windows`, `monitor_grace` an `hosts`).

## [1.39.0] – 2026-12-09

### Hinzugefügt
- **Wartungsmodus** ([#48](https://github.com/HiCubeBot/tesseract/issues/48)):
  - Wartung pro Host (Kopf der Host-Seite) oder für mehrere Hosts (Auswahl in der Host-Liste),
    sofort oder geplant mit Beginn und Ende, für den ganzen Host oder nur bestimmte Pfade.
  - Besucher bekommen `503` mit `Retry-After` und eine frei gestaltbare Wartungsseite:
    Markdown oder eigenes HTML, Logo und Dateien eingebettet (bis 1 MB), Countdown,
    deutsch/englisch, Vorschau im Editor, strenge Content-Security-Policy.
  - Vorlagen unter Einstellungen › Wartungsseiten (Standard, Geplante Wartung, Umzug).
  - Ausnahmen: Admin-Geräte, freigegebene Geräte des Hosts, interne Netze, IP-Listen, Pfade.
  - Uptime-Monitor meldet während der Wartung keinen Ausfall; die Statusseite zeigt laufende und
    geplante Wartungen.
  - Audit-Log und – optional – Benachrichtigungen „Wartung begonnen“/„Wartung beendet“.
  - Details: [docs/operations.md](docs/operations.md#wartungsmodus).

### Hinweis
- Datenbank-Migration `0038` (neue Spalten an `hosts`, Tabelle `maintenance_templates`).
- Geplanter Beginn und geplantes Ende brauchen einen laufenden Controller.

## [1.38.0] – 2026-12-09

### Hinzugefügt
- **Nodes aus dem Controller aktualisieren** ([#30](https://github.com/HiCubeBot/tesseract/issues/30)):
  - Nodes zeigt „Update verfügbar“, wenn ein Agent älter ist als der Controller, oben eine
    Übersicht mit **Alle aktualisieren** und je Node **Aktualisieren**.
  - Neuer optionaler Dienst `updater` auf den Nodes (Compose-Profil `updater`, einschalten mit
    `node.sh --update --updater`): setzt die Version in der `.env`, lädt die Images, startet
    Caddy und Agent neu und stellt die alte Version wieder her, wenn sich der neue Agent nicht
    binnen 3 Minuten meldet. Der Agent selbst bekommt keinen Zugriff auf Docker.
  - Gestaffelt: immer nur ein Node gleichzeitig; schlägt einer fehl, bleiben die übrigen
    unverändert.
  - Ohne Updater zeigt Nodes den Befehl zum Aktualisieren von Hand.
  - Audit-Log (Start, Erfolg, Fehler) und Benachrichtigungen „Node aktualisiert“,
    „Update eines Nodes fehlgeschlagen“ und – nach 3 Tagen – „Node veraltet“.

### Hinweis
- Der Updater bindet den Docker-Socket ein (Root-Rechte auf dem Node) und ist deshalb
  ausgeschaltet, bis `--updater` gesetzt wird. Details: [docs/agent.md](docs/agent.md#nodes-aus-dem-controller-aktualisieren).
- Bestehende Nodes brauchen einmal von Hand das Update auf diese Version (mit `--updater`), danach
  geht es aus dem Controller.

## [1.37.0] – 2026-12-09

### Hinzugefügt
- **Karte überarbeitet** ([#50](https://github.com/HiCubeBot/tesseract/issues/50)):
  - Ab Zoom 3 lädt die Karte genauere Grenzen (Natural Earth 50m) nach – kleine Länder wie
    Luxemburg, Malta oder Singapur sind sichtbar und anklickbar, Punkte ebenfalls.
  - **Länder eingefärbt** nach Anzahl (logarithmisch, mit Legende); Darstellung Punkte,
    Länder oder beides.
  - Bei „Alle“ zeigt ein **roter Ring** den Anteil der Abgelehnten je Punkt.
  - **Filter nach Host**; Host › Statistik verlinkt direkt auf die Karte des Hosts.
  - **Stadt oder Netzbetreiber anklicken:** Anfragen, Abgelehnte und die häufigsten Adressen,
    je mit Link zu den Logs und „Sperren“ (die IP oder ihr /24 bzw. /64, 24 Stunden).
  - Neue Suchbegriffe in den Logs: `city:Karlsruhe`, `asn:AS3320`.
  - Vollbild, Bedienung per Tastatur (Pfeile, +/−, 0, Esc), Tabelle als barrierefreie
    Alternative, besserer Kontrast im dunklen Design, kompakte Bedienelemente auf dem Handy.

## [1.36.0] – 2026-12-09

### Hinzugefügt
- **Grafana-Dashboards im Repository** ([#49](https://github.com/HiCubeBot/tesseract/issues/49)):
  - `docker/grafana/dashboards/` mit Dashboards für Prometheus (Nodes und Versionen,
    Anfragen, Fehler, Zertifikate), Loki und VictoriaLogs (Anfragen je Host, Abgelehnte nach
    Grund, WAF-Regeln, Länder, Top-IPs, Netzbetreiber, Antwortzeiten, Logs). Variablen für
    Datenquelle, Node und Host, keine fest eingetragenen UIDs.
  - **Wege der Anfragen** als Sankey-Diagramm: Herkunft (Zertifikat, benanntes Netz, LAN,
    Internet) → Host → Ergebnis (durchgelassen, WAF, mTLS, IP …).
  - Optionales **Grafana im Compose-Stack** (Profil `grafana`) mit Provisioning für
    Datenquellen und Dashboards; die Plugins werden beim Start installiert.
  - Der Download unter Einstellungen › Metriken liefert genau diese Dateien aus (auch für Loki
    und VictoriaLogs), ein Test prüft das.
- Neue Metriken: `tesseract_node_info` (Versionen von Agent und Caddy je Node),
  `tesseract_certificate_expiry_timestamp_seconds` (CA, Node-Zertifikate, hochgeladene
  Zertifikate).
- Label `origin` an `tesseract_requests_total` und Feld `origin` für Loki/VictoriaLogs.

### Geändert
- VictoriaLogs im Compose-Stack standardmäßig v1.54.0 (vom Grafana-Plugin vorausgesetzt).

## [1.35.1] – 2026-11-30

### Behoben
- **Zugriffsrechte nach jedem Update weg:** SQLite baut bei manchen Migrationen die Tabelle
  `hosts` neu auf (neue Tabelle, Daten kopieren, alte löschen, umbenennen). Weil die
  Fremdschlüssel dabei aktiv waren, löschte das Entfernen der alten Tabelle per
  `ON DELETE CASCADE` alle abhängigen Zeilen: Freigaben der Hosts, Pfad-Regeln, Bereiche,
  Netz-Regeln und den Versionsverlauf. Migrationen laufen jetzt mit abgeschalteten
  Fremdschlüsseln, danach prüft Tesseract die Verweise (`PRAGMA foreign_key_check`).
  Ein Test migriert eine Datenbank mit Freigaben von 0032 bis zum aktuellen Stand.

### Upgrade
- Schon verlorene Freigaben, Bereiche und Versionen stellt das Update nicht wieder her.
  Entweder unter Zugriff neu vergeben oder eine Sicherung von **vor** dem letzten Update
  einspielen (Einstellungen › Sicherungen) und danach auf 1.35.1 aktualisieren.

## [1.35.0] – 2026-11-30

### Hinzugefügt
- **Netze und Sicherheit je nach Netz** ([#39](https://github.com/HiCubeBot/tesseract/issues/39)):
  - Die IP-Listen heißen jetzt **Netze** und haben eine optionale Notiz (z. B. „VLAN 20,
    Switch im Keller“); ein Netz kann mehrere Bereiche haben. Alle bisherigen Listen bleiben
    erhalten, „Interne Netze“ und vertrauenswürdige Proxys nutzen sie weiter.
  - **Eigene Netze pro Host** zusätzlich zu den zentralen.
  - Host › Sicherheit › **Je nach Netz unterschiedlich (Erweitert)**, standardmäßig aus:
    Regeln in fester Reihenfolge Netz → Zugriff (öffentlich, nur mit Zertifikat, gesperrt),
    Freigaben, WAF-Modus und Paranoia-Level, Host-Anmeldung, Authelia – plus „Alle anderen“
    mit den Einstellungen des Hosts. Die erste passende Regel gilt, Bereiche gelten weiter.
  - Netze ohne Zertifikatspflicht: Caddy fragt beim Handshake nur noch nach dem Zertifikat
    und prüft pro Anfrage.
  - Die greifende Netz-Regel steht im Zugriffs-Log (auch Loki/VictoriaLogs) und ist mit
    `net:` suchbar.

### Upgrade
- Datenbank-Migration `0036`.

## [1.34.0] – 2026-11-30

### Hinzugefügt
- **Host-Anmeldung mit Passkey / Hardware-Token** ([#42](https://github.com/HiCubeBot/tesseract/issues/42)):
  - WebAuthn-Schlüssel gehören zur Person, mehrere möglich (z. B. Haupt- und Ersatz-Token).
    Registrieren über den Einrichtungslink („Sicherheitsschlüssel hinzufügen“ oder „Passkey
    dieses Geräts“), entfernen durch die Person oder den Admin.
  - Pro Host: gemeinsames Passwort an/aus und Faktor der Person – keiner, TOTP, Passkey oder
    „TOTP oder Passkey“. Damit geht der Token als zweiter Faktor nach dem Passwort oder
    passwortlos.
  - Option „nur Hardware-Token“: Synchronisierte Passkeys zählen dann nicht (Flag „backup
    eligible“).
  - Gleiche WebAuthn-Grundlage wie die Admin-Passkeys; RP-ID ist die Controller-Domain. Weil
    die Anmeldeseite dort läuft, gilt ein Passkey für Hosts unter allen Domains.
  - Audit-Log für hinzugefügte und entfernte Schlüssel, Anmeldungen mit `passkey`/`passkey_hw`.

### Upgrade
- Datenbank-Migration `0035`.

## [1.33.0] – 2026-11-30

### Hinzugefügt
- **Host-Anmeldung mit TOTP** ([#41](https://github.com/HiCubeBot/tesseract/issues/41)):
  - TOTP gehört zur Person und gilt für alle Hosts. Einrichten über einen Einrichtungslink
    (Nutzer › Person, 7 Tage, mit QR-Code): Die Person scannt den QR-Code mit ihrer
    Authenticator-App und bekommt 10 Wiederherstellungscodes. Zurücksetzen durch den Admin.
  - Pro Host wählbar: Passwort, Passwort + TOTP oder nur TOTP. Anmelden dürfen die für den
    Host freigegebenen Personen (Name oder E-Mail + Code).
  - Geheimnis verschlüsselt in der Datenbank, jeder Code nur einmal gültig, Bremse pro Person
    (10 Fehlversuche in 15 Minuten) zusätzlich zur Bremse pro IP und Host.
  - „Dieses Gerät 30 Tage merken“: weitere Hosts mit TOTP fragen auf diesem Gerät keinen Code
    mehr; das Passwort eines Hosts gilt weiter nur für ihn.
  - Der Dienst bekommt die Person als `Remote-User`/`Remote-Email`.
  - Audit-Log mit Person, Wiederherstellungscodes und Änderungen an TOTP.

### Upgrade
- Datenbank-Migration `0034`. Der Einrichtungslink `/a/*` und `/api/account/*` sind auf der
  Controller-Domain öffentlich.

## [1.32.0] – 2026-11-30

### Hinzugefügt
- **Host-Anmeldung durch Tesseract** ([#40](https://github.com/HiCubeBot/tesseract/issues/40)):
  Ein Host lässt sich mit einem gemeinsamen Passwort schützen – ohne Authelia und ohne
  Gerätezertifikat (Host › Sicherheit › Host-Anmeldung).
  - Caddy fragt per `forward_auth` beim Controller nach. Ohne Anmeldung geht es auf eine
    schlichte Anmeldeseite unter der Controller-Domain (`/h/<id>`) und danach mit einem
    Einmal-Code zurück zum Host. Agent-Nodes erreichen den Controller über `TESSERACT_DOMAIN`.
  - Sitzungs-Cookie nur für die Host-Domain (`__Host-`, `Secure`, `HttpOnly`, `SameSite=Lax`),
    Dauer 1 Stunde bis 30 Tage, Abmelden unter `/.tesseract/auth/logout`. Ein neues Passwort
    beendet alle Anmeldungen.
  - Gegen CSRF und Login-CSRF: Origin-Prüfung beim Anmelden, Einmal-Code an ein State-Cookie
    des Browsers gebunden. Zurück geht es nur auf Pfade des Hosts (keine offene Weiterleitung).
  - Bremse (5 Fehlversuche pro IP und Host in 15 Minuten), Fehlversuche zählen für die
    Auto-Sperre, Audit-Log `host_login`/`host_login_failed`/`host_logout`.
  - Pro Bereich ein- oder abschaltbar, z. B. `/api` ohne Anmeldung; neuer Log-Grund
    „nicht angemeldet“.

### Upgrade
- Datenbank-Migration `0033` (läuft beim Start). Die Anmeldeseite `/h/*` und `/api/hostauth/*`
  sind auf der Controller-Domain öffentlich, auch mit `TESSERACT_ADMIN_NETWORKS`.

## [1.31.1] – 2026-11-29

### Behoben
- **Host-Statistik „Fehler 500“ mit VictoriaLogs bzw. Loki:** Hat ein Host im Zeitraum oder
  Vorzeitraum keine passenden Einträge (z. B. neue oder selten genutzte Hosts), liefert der
  Log-Speicher für Median und Summen `NaN`. Das brach die Auswertung ab. Solche Werte zählen
  jetzt als „keine Daten“.

## [1.31.0] – 2026-11-29

### Hinzugefügt
- **Mobile Ansicht für das ganze Control Panel** ([#37](https://github.com/HiCubeBot/tesseract/issues/37)):
  - Unter 820 px Breite eine Kopfleiste mit Menüknopf; die Seitenleiste fährt von links herein
    und schließt beim Seitenwechsel, mit Escape oder Tippen daneben.
  - Tabellen werden auf dem Handy (bis 640 px) zu Karten: je Zeile ein Block, der Spaltenname
    steht vor dem Wert. Kreuztabellen (Zugriffsmatrix, Nutzung) scrollen in ihrem Rahmen.
  - Reiter (Statistik, Einstellungen, Host) bleiben einzeilig zum Wischen, der aktive Reiter
    ist sichtbar.
  - Speichern-Leiste beim Host einzeilig, Erreichbarkeit unter Statistik › Betrieb mit Name
    über der Leiste.
  - Diagramme und Herkunftskarte per Antippen: Werte erscheinen beim Tippen; auf der Karte
    scrollt senkrechtes Wischen die Seite, zwei Finger zoomen.
  - Profil- und Abmelden-Knopf mit 44 px Touch-Fläche. Geprüft bei 360, 390 und 768 px, hell
    und dunkel – keine Seite scrollt waagerecht.

## [1.30.2] – 2026-11-26

### Behoben
- **Oberfläche von unterwegs per Zertifikat – „Empty Response“ ohne Zertifikatsabfrage:** Mit
  `TESSERACT_ADMIN_NETWORKS` brach Caddy auch die HTTP-Umleitung (Port 80) der Oberfläche für
  Anfragen von außen ab. Wer die Adresse ohne `https://` aufrief (oder aus dem Verlauf mit
  `http://`), kam nie bis zur Zertifikatsabfrage – über HTTP gibt es kein Zertifikat. Gibt es
  Personen mit Zugriff per Gerätezertifikat, leitet Port 80 jetzt immer auf HTTPS um; dort
  bricht Caddy für Fremde ohne Zertifikat weiter ab.

## [1.30.1] – 2026-11-26

### Behoben
- Kennzahl-Karten ohne Verlaufslinie (z. B. Statistik › Betrieb): Der Untertitel klebte am
  unteren Rand und wurde abgeschnitten. Der Abstand unten entfällt jetzt nur noch, wenn eine
  Verlaufslinie bündig abschließt.

## [1.30.0] – 2026-11-26

### Hinzugefügt
- **Statistik › Bot-Schutz:** eigener Reiter für Anubis – zur Prüfung geschickt, abgewiesen,
  bestanden (mit Quote) und „nie bestanden“ (geprüfte Adressen, die die Aufgabe nie gelöst
  haben – meist Bots ohne JavaScript), jeweils mit Vergleich zum Vorzeitraum und Verlauf.
  Dazu je Host, Herkunftsländer, abgefangene Clients (User-Agent mit Erkennung als Bot, App
  oder Browser) und die häufigsten Adressen mit Ergebnis. Zeitraum 24 h / 7 / 30 Tage, je Node.
  Hinweis, wenn Anubis noch nicht eingerichtet oder kein Host geschützt ist.

## [1.29.2] – 2026-11-26

### Behoben
- **Anubis startete nicht:** `cannot create config "tesseract_anubis-policy" in read-only
  service anubis`. Compose schreibt die mitgelieferte Policy (`configs: content`) beim Anlegen
  in den Container – das geht nicht, wenn er nur lesbar ist. `read_only` ist beim Anubis-Dienst
  raus (Controller-Stack und Node-Vorlage); keine neuen Rechte und keine Capabilities bleiben.

## [1.29.1] – 2026-11-26

### Geändert
- **`.env.example` auf Englisch und reines ASCII** – Umlaute und Sonderzeichen machten in nano
  & Co. Probleme. Eigene `.env`-Dateien bleiben, wie sie sind; `tesseract env migrate` übernimmt
  alle Werte in die neue Vorlage.
- **Compose-Profile als Standard:** `COMPOSE_PROFILES=anubis,victorialogs` steht in der Vorlage,
  dazu ein kurzer Überblick über alle Profile (`anubis`, `victorialogs`, `loki`, `docker`).
  VictoriaLogs ist dort schon angebunden (`TESSERACT_LOKI_URL`, `TESSERACT_LOKI_KIND`), damit der
  Container auch Einträge bekommt. Wer migriert, bekommt beides als neue Einträge – vorher den
  Probelauf ansehen.
- Doku: „.env migrieren“ Schritt für Schritt mit Erklärung des Docker-Befehls.

## [1.29.0] – 2026-11-26

### Hinzugefügt
- **Bot-Schutz mit Anubis** ([#29](https://github.com/HiCubeBot/tesseract/issues/29)): pro Host
  unter Sicherheit einschaltbar, wahlweise nur für bestimmte Pfade. Browser lösen vor dem Dienst
  eine kurze Proof-of-Work-Aufgabe, KI-Crawler und Scraper werden teuer oder abgewiesen.
- Ein Anubis je Node (Compose-Profil `anubis`, auch auf Agent-Nodes), Caddy fragt per
  `forward_auth` – ein Container für alle Hosts. Mitgelieferte Policy = Standard von Anubis,
  aber `DENY: 403` (bei `forward_auth` hieße 200 „durchlassen“).
- Ausnahmen ohne Prüfung: Pfade je Host (Apps, APIs, WebDAV), Geräte mit freigegebenem
  Zertifikat, interne Netze (abschaltbar) und erwünschte Bots per User-Agent (Einstellungen ›
  Integrationen). Reihenfolge: IP-Filter → Zertifikat → WAF → Bot-Schutz → Authelia → Dienst.
- Grund „Bot-Schutz“ in Logs, Statistik und Karte; Statistik › Sicherheit zeigt geprüfte,
  abgewiesene und bestandene Anfragen. Docker-Label `tesseract.bot`; Migration 0032
- `.env`: `ANUBIS_DIFFICULTY`, `ANUBIS_KEY`, `ANUBIS_VERSION`

## [1.28.0] – 2026-11-26

### Hinzugefügt
- **WAF-Regeln** ([#36](https://github.com/HiCubeBot/tesseract/issues/36)): neue Seite mit allen
  Regeln des OWASP CRS – Kategorie, Meldung, Paranoia-Level, Schweregrad, Tags – und ihren
  Treffern der letzten 24 h, 7 und 30 Tage; Suche und Filter (Kategorie, Level, „nur mit
  Treffern“). Je Regel: betroffene Hosts, Pfade und Felder, aktive Ausnahmen.
- Der Katalog wird beim Image-Build aus den CRS-Dateien der coraza-caddy-Version im Caddy-Image
  erzeugt (`backend/scripts/crs_catalog.py`); coraza-caddy ist dafür fest gepinnt (v2.6.2, CRS
  4.25.0). Ein Test prüft, dass Katalog und Caddy-Image zusammenpassen.
- **Zentrale Ausnahmen:** Übersicht über alle Hosts und Bereiche, mit Kommentar, Urheber, Datum
  und optionalem Ablauf (danach greift die Regel wieder, mit Audit-Eintrag).
- **Gezielte Ausnahmen:** Regel nur für ein Feld (`ARGS:content`, `REQUEST_HEADERS:User-Agent`,
  `REQUEST_COOKIES:sid` …) und/oder nur unter einem Pfad statt ganz abschalten – als
  `ctl:ruleRemoveTargetById`/`ruleRemoveById` vor dem CRS, Ziel und Pfad streng geprüft.
- Log-Einträge merken sich das betroffene Feld („found within ARGS:q“); „Fehlalarm: gezielte
  Ausnahme …“ schlägt Feld und Pfad vor. Regel-IDs in Logs, Statistik und Host › Sicherheit
  führen zur Regel. Migration 0031

## [1.27.0] – 2026-11-26

### Hinzugefügt
- **`.env` nach einem Update migrieren** ([#35](https://github.com/HiCubeBot/tesseract/issues/35)):
  `tesseract env migrate .env [--dry-run]` baut die `.env` auf Grundlage der aktuellen
  `.env.example` neu auf und übernimmt alle eigenen Werte exakt. Auskommentierte Variablen der
  Vorlage werden aktiviert, wenn sie gesetzt waren; unbekannte landen in „Eigene/veraltete
  Einträge“ am Ende; vorher eine Sicherung `.env.bak-…`. Geheimnisse in der Ausgabe maskiert.
  Die `.env.example` liegt jetzt im Image (`/app/.env.example`) – Aufruf per Docker siehe
  [docs/operations.md](docs/operations.md#env-nach-einem-update-migrieren).

## [1.26.4] – 2026-11-25

### Behoben
- **Handy fragt nicht nach dem Zertifikat („Empty Response“ von unterwegs):** Über HTTP/3
  (QUIC) schicken Browser keine Client-Zertifikate und zeigen auch keine Auswahl. Wo das
  Zertifikat nur optional abgefragt wird (Oberfläche, Hinweisseite, intern ohne Zertifikat),
  kam die Anfrage so still ohne Zertifikat an und wurde von außen abgebrochen. Sobald ein Host
  Client-Zertifikate abfragt, spricht Caddy jetzt nur HTTP/1.1 und HTTP/2.
- Log-Ansicht: zeigt das Protokoll (HTTP/1.1, 2 oder 3) einer Anfrage.

## [1.26.3] – 2026-11-25

### Behoben
- **Zugriff per Gerätezertifikat von unterwegs:** Mit `TESSERACT_ADMIN_NETWORKS` brach Caddy
  auch für Personen mit „Zugriff auf Tesseract“ jede Verbindung von außerhalb ab („Empty
  Response“, z. B. über mobile Daten). Ihre Geräte sind jetzt ausgenommen – erkannt am
  Fingerabdruck des Zertifikats. Für alle anderen, auch die Passwort-Anmeldung, gelten die
  Admin-Netze weiter.

## [1.26.2] – 2026-11-25

### Behoben
- **Neues Gerät kommt trotz Freigabe nicht durch:** Hatte ein Gerät einen Host schon einmal ohne
  Zertifikat geöffnet (z. B. die Kein-Zugang-Seite), nahm der Browser diese TLS-Sitzung bei jeder
  neuen Verbindung wieder auf – ohne Zertifikat, auch nachdem eins installiert war. Erst ein
  Neuladen der Caddy-Config (z. B. Freigabe entfernen und wieder hinzufügen) half. Betroffen
  waren Hosts mit Hinweisseite, „aus internen Netzen ohne Zertifikat“ oder öffentlichen Pfaden.
  Jetzt schaltet Tesseract die TLS-Sitzungswiederaufnahme ab, sobald ein Host Zertifikate
  abfragt, und schließt die Verbindung nach einer Ablehnung („Kein Zugang“) – die nächste
  Anfrage startet mit Zertifikat.

## [1.26.1] – 2026-11-25

### Behoben
- **QR-Codes nicht scanbar:** Das SVG hatte eine feste Größe ohne `viewBox` – beim Verkleinern
  schnitt der Browser rechts und unten ab. Jetzt skalierbar mit Ruhezone von 4 Modulen, scharfen
  Kanten und etwas größer (Zertifikat aufs Handy 200 px, Einladung 180 px).

## [1.26.0] – 2026-11-25

### Geändert
- **Profil statt Knopfleiste:** Unten in der Seitenleiste stehen nur noch zwei Knöpfe – Profil
  und Abmelden. Die neue Seite Profil (`#/profile`) zeigt das Konto und stellt Sprache
  (Wie Browser, Deutsch, English) und Farbschema (Wie System, Hell, Dunkel) ein; für Admins mit
  Links zu Passwort und Passkeys. Auch für Personen, die per Gerätezertifikat angemeldet sind.

## [1.25.1] – 2026-11-25

### Hinzugefügt
- **Geräte entsperren:** Gesperrte Geräte lassen sich unter Geräte wieder freigeben – das
  bisherige Zertifikat gilt dann wieder für alle Freigaben (Audit `device_unrevoked`). Nicht
  möglich, solange die Person gesperrt ist oder ihr Geräte-Kontingent voll ist.

### Behoben
- Geräteliste: „Zertifikat“ steht jetzt bei jedem nicht gesperrten Gerät. Ohne hinterlegte Kopie
  (vor 1.22 ausgestellt oder „Aufbewahren“ aus) bietet der Knopf an, ein neues auszustellen.
- Nodes: „Node hinzufügen“ war doppelt vorhanden – jetzt nur noch oben.
- Statistik › Karte: Der Tooltip zeigt bei „Alle“ „… Anfragen“ statt „… abgelehnt“, bei
  „Angenommen“ „… angenommen“.
- Übersetzung: Auswahl Alle/Abgelehnt/Angenommen, „unbegrenzt“ und der leere Kartentext.

## [1.25.0] – 2026-11-25

### Hinzugefügt
- **Mehrsprachigkeit** ([#31](https://github.com/HiCubeBot/tesseract/issues/31)): Die Oberfläche
  gibt es auf Deutsch und Englisch. Die Sprache folgt dem Browser und lässt sich in der
  Seitenleiste (DE/EN) und auf der Anmeldeseite umschalten; Zahlen, Daten und Ländernamen in der
  gewählten Sprache. Fehlermeldungen der API, Ereignisse und Metriken werden mit übersetzt.
- Öffentliche Seiten (Einladung, Verlängern, Statusseite) folgen der Browser-Sprache; die
  Kein-Zugang-Seite von Caddy kommt nach `Accept-Language` auf Deutsch oder Englisch.
- Benachrichtigungen (ntfy, E-Mail, Webhook) in einstellbarer Sprache: Einstellungen ›
  Benachrichtigungen › „Sprache der Meldungen“.
- Für Entwickler: Texte über `t('…')` mit Deutsch als Schlüssel, Übersetzungen in
  `frontend/src/lib/i18n/en.json`; `npm run check` meldet neue feste Texte und fehlende
  Übersetzungen ([docs/frontend.md](docs/frontend.md#mehrsprachigkeit-i18n)).

## [1.24.0] – 2026-11-25

### Hinzugefügt
- **Zugriff auf Tesseract für einzelne Personen – nur per mTLS**
  ([#33](https://github.com/HiCubeBot/tesseract/issues/33)): Unter Nutzer › Person ›
  „Zugriff auf Tesseract“ die Rolle wählen – Lesen, Eigene Dienste oder Admin (Standard: kein
  Zugriff). Die Person öffnet die Oberfläche dann von jedem ihrer aktiven Geräte, ohne Passwort
  und Login-Formular. Der Controller erkennt Gerät → Person → Rolle bei jeder Anfrage; gesperrte
  oder abgelaufene Geräte verlieren den Zugriff sofort. Rechte zentral geprüft (Positivliste),
  die Oberfläche zeigt nur, was die Rolle darf.
- „Eigene Dienste“ sieht nur freigegebene Hosts (Statistik, Verlauf); neue Seite „Mein Zugang“
  mit Rolle, eigenen Geräten und freigegebenen Diensten.
- Audit-Log zeigt Person und Gerät statt „admin“, z. B. `Anna (iPhone)`.
- Mit „Oberfläche nur mit Admin-Zertifikat“ lässt Caddy auch die Geräte dieser Personen durch.
- `/api/auth/me` liefert Rolle, Person und Gerät; Migration 0030

## [1.23.0] – 2026-11-25

### Hinzugefügt
- **robots.txt pro Host** ([#32](https://github.com/HiCubeBot/tesseract/issues/32)): Caddy
  beantwortet `/robots.txt` selbst, noch vor Zertifikat und WAF – der Dienst muss nichts tun.
  Unter Hosts › Sicherheit › robots.txt: Alles erlauben, Alles verbieten, KI-Crawler verbieten
  (Suchmaschinen bleiben erlaubt), Nur bestimmte Pfade sperren oder eigener Text mit
  Syntaxprüfung und Vorschau; optional `Sitemap:`. „robots.txt des Dienstes übernehmen“ lädt
  die Datei vom Ziel als Startpunkt.
- Einstellungen › Allgemein › robots.txt: Standard für neue Hosts, Liste der KI-Crawler und
  „Hosts nur mit Zertifikat: alles verbieten“ (Standard an – mTLS-Hosts ohne eigene Einstellung
  liefern `Disallow: /` statt der Kein-Zugang-Seite).
- Docker-Label `tesseract.robots` (`off`, `allow`, `deny`, `deny-ai`); Migration 0029

## [1.22.1] – 2026-11-25

### Behoben
- **Fehler 421 beim Seitenwechsel:** Mit einem Wildcard-Zertifikat schicken Browser Anfragen an
  Tesseract manchmal über eine noch offene Verbindung eines anderen Hosts. Caddy weist das bei
  Client-Zertifikaten mit 421 (Misdirected Request) ab – zu Recht, sonst ließe sich mTLS
  umgehen –, und die Browser versuchen es nicht von selbst erneut. Die Oberfläche wiederholt
  solche Anfragen jetzt automatisch über eine eigene Verbindung; F5 ist nicht mehr nötig.

## [1.22.0] – 2026-11-24

### Hinzugefügt
- **Gerätezertifikate später erneut abrufen:** Die `.p12` neuer und verlängerter Geräte samt
  Passwort wird verschlüsselt aufbewahrt. Unter Geräte › „Zertifikat“ lässt sie sich jederzeit
  wieder herunterladen, das Passwort anzeigen oder die Kopie löschen (Audit-Log vermerkt jeden
  Abruf). Abschaltbar unter Einstellungen › Zertifizierungsstelle; Ausschalten löscht alle
  Kopien, gesperrte Geräte verlieren ihre sofort. Geräte von vor 1.22 haben keine Kopie –
  einmal „Verlängern“
- **Aufs Handy per QR-Code:** Nach dem Ausstellen, Verlängern oder Abrufen erzeugt „Aufs Handy
  (QR-Code)“ einen Download-Link (15 Minuten, höchstens 3 Abrufe, ohne Passwort im Link) – mit
  der Kamera scannen, die `.p12` landet direkt auf dem Handy (`/api/dl/…`); Migration 0028

## [1.21.0] – 2026-11-24

### Hinzugefügt
- **Tesseract selbst darf zugreifen:** Der Controller hat jetzt ein eigenes Client-Zertifikat aus
  der Zertifizierungsstelle (1 Jahr gültig, erneuert sich selbst, auch nach einem Wechsel des
  Zwischenzertifikats) und nutzt es für Benachrichtigungen an ntfy und Webhooks. Bei Hosts mit
  Zertifikatspflicht lässt es sich unter Zugriff freigeben („Tesseract selbst darf zugreifen“) –
  unabhängig von IP-Adresse und Docker-Netz, ohne das Docker-Netz als intern freizugeben;
  Migration 0027

## [1.20.1] – 2026-11-24

### Behoben
- **ntfy hinter Tesseract mit WAF:** Nachrichten gingen mit „403“ verloren, weil Coraza (Regel
  920340, Inhalt ohne `Content-Type`) sie blockierte. Tesseract sendet jetzt
  `Content-Type: text/plain; charset=utf-8`
- **ntfy: verständliche Fehlermeldung statt „Client error '403 Forbidden'“** – sagt, ob die
  Anmeldung fehlt, der Benutzer kein Schreibrecht auf das Thema hat (mit passendem
  `ntfy access …`-Befehl) oder die Antwort gar nicht von ntfy, sondern von einem Proxy davor kommt
- ntfy mit **Benutzer und Passwort**: im Feld „Zugangstoken“ geht jetzt auch `benutzer:passwort`
  (Basic Auth) statt eines Tokens `tk_…`

## [1.20.0] – 2026-11-23

### Geändert
- **Öffentliche Statusseite nur noch auf Wunsch:** Einstellungen › Allgemein › „Öffentliche
  Statusseite“ schaltet sie ein, **standardmäßig ist sie aus**. Solange sie aus ist, antwortet
  `/api/status` mit 404, und Caddy lässt `/status` und `/api/status` nicht an
  `TESSERACT_ADMIN_NETWORKS` bzw. dem Admin-Zertifikat vorbei. Wer die Statusseite seit 1.17
  nutzt, muss sie nach dem Update einmal einschalten

## [1.19.0] – 2026-11-23

### Hinzugefügt
- **Länder auf der Karte anklickbar:** Ein Klick auf ein Land (oder in der Länderliste) zoomt
  heran, hebt es hervor und zeigt daneben Anfragen, Abgelehnte, die häufigsten Ziele und einen
  Link zu den Log-Einträgen; Städte und Netzbetreiber dann nur für dieses Land. Erneuter Klick
  oder „×“ hebt die Auswahl auf. Die kleine Karte unter Sicherheit sowie die Länderlisten unter
  Sicherheit und in der Host-Statistik öffnen die Karte direkt mit dem Land
  (`#/stats-map?country=DE`, `GET /api/stats/geo?country=DE`)

## [1.18.0] – 2026-11-23

### Geändert
- **Übersicht überarbeitet:** Kennzahlen mit Verlauf – Anfragen und Abgelehnte der letzten
  24 Stunden (mit Vergleich zum Vortag), aktive Hosts (mit nicht erreichbaren aus dem
  Uptime-Monitor), Nodes online, freigegebene Geräte, bald ablaufende Zertifikate; jede Kachel
  führt zur passenden Seite. Verkehr der letzten 24 Stunden als Diagramm, „Dienste“ mit Zustand
  und Anfragen je Host, Hinweis bei Ausfällen, „Alles läuft“, wenn nichts zu tun ist. Lädt jede
  Minute neu; „Config erneut übertragen“ nur noch bei Nodes, die es brauchen

## [1.17.0] – 2026-11-23

### Hinzugefügt
- **Uptime-Monitor:** Tesseract prüft jede Minute, ob die Nodes verbunden sind und die Ziele der
  Hosts antworten – beim lokalen Node der Controller selbst, bei Agent-Nodes der Agent (vom
  Node aus, also auch für interne Ziele). Ein Ausfall zählt ab dem zweiten Fehlschlag in Folge;
  Beginn und Ende landen als Vorfall und im Audit-Log, neue Benachrichtigungen „Dienst nicht
  erreichbar“ / „wieder erreichbar“. Je Host abschaltbar (Allgemein › Überwachung)
- **Statistik › Betrieb:** Anfragen, Daten und Abgelehnte seit Beginn der Aufzeichnung,
  Erreichbarkeit der Nodes und Hosts der letzten 30 Tage als Tagesbalken (ohne Ausfall / unter
  30 Min. / ab 30 Min.), Zertifikate (Erneuerungen, nächste Abläufe), Rekorde (stärkster Tag,
  stärkste Stunde, meiste Daten, größte Abweisungs-Welle, schnellster und langsamster Host) und
  die letzten Ausfälle (`GET /api/monitor`, `GET /api/stats/operations`)
- **Öffentliche Statusseite** unter `https://<TESSERACT_DOMAIN>/status`: je Host wählbar („Auf der
  öffentlichen Statusseite zeigen“, mit eigenem Namen), zeigt nur Name, aktuellen Stand und die
  Erreichbarkeit der letzten 90 Tage – keine Domains oder Adressen. Ohne Anmeldung erreichbar,
  auch bei `TESSERACT_ADMIN_NETWORKS` (`GET /api/status`); Migration 0026

## [1.16.0] – 2026-11-23

### Hinzugefügt
- **Statistik › Karte:** eigener Tab mit zoombarer Weltkarte (Mausrad, Doppelklick, Ziehen,
  Pinch), nahe Punkte werden je nach Zoom zusammengefasst („Karlsruhe +8“). Daneben Ranglisten
  nach Ländern, Städten und Netzbetreibern; Filter Alle / Abgelehnt / Angenommen, Zeitraum,
  Node (`GET /api/stats/geo`)
- **Städte und Netzbetreiber:** `TESSERACT_GEOIP_AUTO=dbip-city` holt die Stadt-Datenbank,
  `+asn` zusätzlich die ASN-Datenbank von DB-IP (z. B. `dbip-city+asn`); eigene ASN-Datei mit
  `TESSERACT_GEOIP_ASN_DB`. Logs speichern Stadt, Koordinaten und Netzbetreiber (auch in
  Loki/VictoriaLogs)
- **Gesamter Zeitraum** unter Traffic & Leistung: Tesseract verdichtet jeden abgeschlossenen Tag
  zu Tageswerten je Host und Node (Anfragen, Daten, Statuscodes, Protokolle, Clients,
  Kompression, Besucher, Median) und hebt sie dauerhaft auf – auch wenn die Einzeleinträge nach
  der Aufbewahrungszeit gelöscht werden. Dazu Rekorde (`GET /api/stats/records`); Migration 0025

### Geändert
- **Sicherheit:** Kennzahlen mit Verlauf und Veränderung zum Vorzeitraum – Anfragen, Abgelehnt,
  ohne Zertifikat, von Coraza blockiert (und „nur erkannt“), vom IP-Filter, Fehlanmeldungen an
  der Oberfläche. Top abgelehnte IPs mit Stadt, Kennzeichen „eigene“ (Adressen freigegebener
  Geräte oder der eigenen Sitzung) und „intern“, „Eigene ausblenden“, direkt „Sperren“ bzw.
  „Wohin?“ für eigene Adressen
- **Traffic & Leistung:** Kennzahlen wie bei den Hosts (Anfragen, Besucher, Daten, Antwortzeit,
  Serverfehler, Kompression) mit Vorzeitraum; Diagramm wählbar je Kennzahl; Zusammensetzung nach
  Statuscodes, HTTP-Version und Clients (Browser, Apps & API, Bots); Pfade (aufgerufen, mit
  Fehlern), Browser/Apps/Bots mit Namen, Statuscodes mit Bedeutung
- Diagramme beschriften die Zeitachse je nach Breite, damit sich nichts überlappt

## [1.15.0] – 2026-11-23

### Hinzugefügt
- **Statistik pro Host:** neuer Tab „Statistik“ auf jeder Host-Seite – Anfragen, Besucher
  (verschiedene Adressen ohne Bots), ausgelieferte und empfangene Daten, Antwortzeit (Median,
  p95), Serverfehler und Anteil komprimierter Antworten, jeweils mit Veränderung zum
  Vorzeitraum und Verlaufslinie. Dazu Anfragen pro Stunde/6 Stunden/Tag mit gestricheltem
  Vorzeitraum, Abgelehnt nach Grund, Herkunft mit abgelehnten Anfragen je Land, Pfade
  (IDs und Bilder zusammengefasst) mit Fehlern und die häufigsten abgelehnten IPs zum Sperren
  (`GET /api/stats/host`)
- **Anfragen der letzten 24 Stunden in der Hostliste** mit Verlaufslinie je Host
  (`GET /api/stats/activity`)
- Logs speichern zusätzlich empfangene Bytes, HTTP-Version und die Kompression der Antwort
  (auch in Loki/VictoriaLogs); Migration 0024
- Beides funktioniert mit SQLite und mit Loki/VictoriaLogs über dieselbe Abfrageschicht

## [1.14.0] – 2026-11-23

### Hinzugefügt
- **Zahlen in der Seitenleiste:** Proxy-Hosts (ohne Entwürfe), Nutzer, gültige Geräte und
  beigetretene Nodes, aufgefrischt bei jedem Seitenwechsel (`GET /api/counts`)

### Geändert
- **Node-Übersicht als kompakte Karten:** Caddy-Version, Hosts mit Anteil öffentlicher Hosts,
  letzter Kontakt, Konfigurationsstand und die Verbindung zum Controller – Adresse aus Sicht des
  Agents und Art der Verbindung (intern, privat, Internet). „Config ansehen“, „Neu
  synchronisieren“ und ein Menü für Bearbeiten, Details, neues Token und Löschen. Darunter eine
  Kurzanleitung „Neuen Node verbinden“. Agents ab 1.14 melden ihre Controller-Adresse mit;
  Migration 0023

## [1.13.0] – 2026-11-23

### Geändert
- **Kein-Zugang-Seite überarbeitet:** Grund als Kennzeichen („403 · Gerätezertifikat“), Hinweis
  zur Einladung und zur Zertifikatsauswahl im Browser, dazu Dienst, eigene IP, Zeit,
  Verarbeitungszeit und Anfrage-ID für Rückfragen. Heller und dunkler Modus nach
  Systemeinstellung
- **README auf Englisch** (die Doku unter `docs/` bleibt deutsch)

## [1.12.0] – 2026-11-22

### Hinzugefügt
- **Aus internen Netzen ohne Zertifikat:** Bei Hosts mit „Nur mit Zertifikat“ (oder geschützten
  Pfaden) pro Host wählbar (Zugriff › „Aus internen Netzen ohne Zertifikat“). Geräte im LAN/VPN
  kommen dann ohne Client-Zertifikat durch, von außen gilt die Zertifikatspflicht weiter.
  Geprüft wird die echte Verbindungs-IP gegen die internen Netze aus Einstellungen ›
  Integrationen. Weil die IP erst nach dem Handshake bekannt ist, bekommen Fremde ohne
  Zertifikat „403 Kein Zugang“ statt eines Handshake-Abbruchs. Migration 0022

## [1.11.0] – 2026-11-22

### Geändert
- **Herkunftskarte für alle Anfragen:** Statistik › Sicherheit zeigt jetzt, woher Anfragen
  insgesamt kommen, mit Filter „Alle“, „Abgelehnt“ (orange) und „Angenommen“ (grün). Anfragen
  ohne Land (private oder lokale Adressen) werden darunter gezählt. Geht auch mit Loki und
  VictoriaLogs (`GET /api/stats/countries?which=all|denied|allowed`)

## [1.10.0] – 2026-11-21

### Hinzugefügt
- **Node-Schnittstelle und Admin-Netze:** `TESSERACT_AGENT_API_PUBLIC` (Standard `true`) nimmt
  die Schnittstelle für die Nodes (`/api/agent/…`, Installationsskript) von
  `TESSERACT_ADMIN_NETWORKS` aus – die Oberfläche bleibt aufs Heimnetz beschränkt, Nodes melden
  sich von überall. `false` beschränkt auch die Nodes. Anzeige unter Einstellungen › Allgemein
- **DNS-Eintrag für die Tesseract-Domain:** Einstellungen › Integrationen › DNS-Einträge legt
  bei Cloudflare einen CNAME oder A/AAAA für `TESSERACT_DOMAIN` an (nie über den Proxy), damit
  Nodes außerhalb des Heimnetzes den Controller finden; beim Start nachgezogen
- Neue öffentliche IPs eines Nodes ziehen die A/AAAA-Einträge seiner Hosts (und beim lokalen
  Node die der Tesseract-Domain) nach

## [1.9.0] – 2026-11-21

### Hinzugefügt
- **DNS-Eintrag automatisch bei Cloudflare:** Beim Anlegen oder Bearbeiten eines Hosts wählbar.
  Pro Domain (Einstellungen › Integrationen › DNS-Einträge) der Standard: CNAME auf einen Namen
  (z. B. den DDNS-Namen) oder A/AAAA auf die öffentlichen IPs des Nodes bzw. eigene IPs,
  optional über den Cloudflare-Proxy; pro Host änderbar. Der Eintrag wird vor dem Übertragen an
  Caddy angelegt, mit dem Host geändert und gelöscht. Fremde Einträge bleiben unangetastet,
  Fehler stehen beim Host. Die Vorab-Prüfung zeigt, was angelegt wird
- Migration 0021 (DNS-Felder am Host)

## [1.8.1] – 2026-11-20

### Behoben
- Übersicht › Letzte Ereignisse: Bei älteren Einträgen lief das Datum in den Titel. Jetzt
  kurz „19.11. 22:52“ (Jahr nur, wenn es nicht das aktuelle ist) in einer breiteren Spalte

## [1.8.0] – 2026-11-20

### Hinzugefügt
- **GeoIP-Datenbank automatisch:** Mit `TESSERACT_GEOIP_AUTO=dbip` holt der Controller
  „IP to Country Lite“ von DB-IP (ohne Konto), prüft die Datei, erneuert sie monatlich und
  übernimmt sie ohne Neustart. Stand und „Jetzt aktualisieren“ unter Einstellungen › Metriken,
  Quellenangabe unter der Karte. Standardmäßig aus (einzige Verbindung nach außen). Sperrt ein
  DNS-Filter wie Pi-hole oder AdGuard die Domain, sagt die Fehlermeldung das

## [1.7.0] – 2026-11-20

### Hinzugefügt
- **Oberfläche nur aus bestimmten Netzen:** `TESSERACT_ADMIN_NETWORKS` in der `.env`
  (kommagetrennt, Standard `0.0.0.0/0,::/0` = alle Netze). Aus anderen Netzen bricht Caddy die
  Verbindung ohne Antwort ab – auch die HTTP-Umleitung. Einladungen, Gerät verlängern, die
  Agent-Schnittstelle, `/metrics` und `/install` bleiben überall erreichbar. Geprüft wird die
  echte Verbindungs-IP. Anzeige unter Einstellungen › Allgemein › Zugang zur Oberfläche

## [1.6.0] – 2026-11-20

### Hinzugefügt
- **Hosts aus Docker-Labels:** Container mit `tesseract.domain` werden zu Proxy-Hosts (Port,
  Ziel, Zugriff, interne Netze, Freigaben, WAF, Prüfart per Label). Lokal liest der Controller
  über `TESSERACT_DOCKER_HOST` (Socket-Proxy im Compose-Profil `docker`), Agents melden ihre
  Container mit `TESSERACT_AGENT_DOCKER_HOST`. Neue Hosts sind Entwürfe, Freigaben nur an
  vorhandene Gruppen/Personen, gestoppte Container schalten ihren Host ab. Einstellungen ›
  Integrationen › Docker-Labels
- **Log-Ansicht und Statistik aus Loki oder VictoriaLogs:** auf Wunsch (Einstellungen ›
  Metriken bzw. `TESSERACT_LOGS_EXTERNAL`) statt aus SQLite – so weit zurück, wie der
  Log-Speicher aufbewahrt
- **Restic als Backup-Ziel:** Repository (REST, S3, B2, SFTP, Verzeichnis) mit Passwort und
  optionalen Zugangsdaten; Repository wird bei Bedarf angelegt, Aufräumen per
  `restic forget --prune`. restic ist im Controller-Image enthalten

### Upgrade
- Migration 0020 (Herkunft der Hosts). `compose.yaml` übernehmen, wer den Socket-Proxy nutzen
  will (Profil `docker`)

## [1.5.0] – 2026-11-19

### Hinzugefügt
- **Heller Modus:** folgt der Systemeinstellung, Umschalter in der Seitenleiste
  (System → Hell → Dunkel), pro Browser gemerkt
- **Favicon** für Browser-Tab und Lesezeichen
- **Hosts in der Liste ein- und ausschalten:** Schalter direkt in der Zeile, neuer Filter
  „Deaktiviert“, deaktivierte Hosts gedimmt

### Geändert
- **Host bearbeiten ist eine eigene Seite** statt der schmalen Seitenleiste neben der Liste:
  Tabs Allgemein · Zugriff · Sicherheit · Verlauf, Aktiv-Schalter im Kopf, Vorab-Prüfungen
  wie beim Anlegen, Speichern-Leiste bleibt beim Scrollen sichtbar. Bei ungespeicherten
  Änderungen fragt ein Tab-Wechsel nach

## [1.4.2] – 2026-11-19

### Hinzugefügt
- **Cloudflare-Token über die `.env`** (`TESSERACT_CLOUDFLARE_TOKEN` oder `…_FILE`): gilt bei
  jedem Start und ist in der Oberfläche gesperrt
- **Zertifikat der Oberfläche per DNS-01:** Ist ein Cloudflare-Token hinterlegt, holt sich auch
  die Oberfläche ihr Zertifikat per DNS – ohne Portweiterleitung und ohne öffentlichen
  DNS-Eintrag (z. B. `tesseract.home.beispiel.de` nur im lokalen DNS). Liegt sie unter einem
  geteilten Wildcard-Zertifikat, nutzt sie dieses
- Caddy nutzt den Token schon beim allerersten Start (`Caddyfile.cloudflare`), bevor der
  Controller seine Config überträgt

### Upgrade
- Der Caddy-Container startet jetzt mit `command: tesseract-caddy` und bekommt
  `TESSERACT_CLOUDFLARE_TOKEN` durchgereicht – `compose.yaml` übernehmen. Mit der alten
  `compose.yaml` läuft alles weiter, nur der allererste Start nutzt dann kein DNS-01

## [1.4.1] – 2026-11-19

### Behoben
- **Öffentliche IPs pro Node:** Bisher gab es nur eine Liste für alle Nodes, die DNS-Prüfung
  bei „Host anlegen“ verglich deshalb auch Hosts auf anderen Nodes mit der IP des Controllers.
  Die IPs stehen jetzt am Node (Nodes › Bearbeiten), die Prüfung nimmt die des gewählten Nodes.
  Eine bisher eingetragene Liste übernimmt der lokale Node (Migration 0019)
- Nodes lassen sich in der Oberfläche bearbeiten (Name, Standort, öffentliche IPs)

## [1.4.0] – 2026-11-19

### Neu
- **Bestehende CA importieren:** Root-Zertifikat mit Root-Schlüssel (Tesseract erzeugt das
  Zwischenzertifikat und vergisst den Root-Schlüssel) oder mit fertigem Zwischenzertifikat samt
  Schlüssel. ECDSA oder RSA (ab 2048 Bit)
- **Wechsel der Root-CA:** neu erzeugt oder importiert. Das alte Zwischenzertifikat bleibt
  vertraut, solange Geräte oder Nodes daran hängen; Agents erneuern ihr Zertifikat danach von
  selbst (`renew_cert` in der Antwort auf den Status)
- **VictoriaLogs** als Log-Speicher neben Loki (`TESSERACT_LOKI_KIND=victorialogs`,
  Compose-Profil `victorialogs`)
- **Node ohne Controller:** Der Agent hebt die zuletzt geladene Config auf und lädt sie wieder,
  wenn Caddy nach einem Neustart ohne Config hochkommt – auch ohne Controller

### Behoben
- Nach einem Wechsel des Zwischenzertifikats blieb das alte nur vertraut, solange Geräte
  daran hingen – Nodes zählten nicht mit und konnten den Kontakt zum Controller verlieren

## [1.3.1] – 2026-11-19

### Neu
- **Dauerhafte IP-Sperre:** Gesperrte IPs lassen sich jetzt auch „für immer“ sperren (bis zum
  Entsperren von Hand); zusätzlich 90 Tage und 1 Jahr als Dauer. Datenbank-Migration 0018

## [1.3.0] – 2026-11-19

### Neu
- **SSO für die Admin-Oberfläche** über OpenID Connect (Authelia, Keycloak, Authentik, Dex …):
  Authorization Code mit PKCE, ID-Token per JWKS geprüft, Admin über Gruppe oder E-Mail.
  Das Admin-Gerätezertifikat bleibt die erste Hürde. Getestet mit Dex und Gruppen aus LDAP
- **Passkeys (WebAuthn)** für Admins – Anmeldung ohne Passwort; mehrere pro Konto
- **Passwort-Anmeldung abschaltbar**, sobald SSO oder ein Passkey eingerichtet ist;
  Notausgang `tesseract admin password-login on`
- **LDAP-Abgleich** für Personen und Gruppen (OpenLDAP, Active Directory, FreeIPA …):
  regelmäßig oder von Hand, mit Vorschau; Deaktivierte oder Entfernte werden gesperrt samt
  Geräten; Schutz vor Fehlkonfiguration. Getestet gegen OpenLDAP
- Anleitung: [docs/anmeldung.md](docs/anmeldung.md)

### Upgrade
- Datenbank-Migration läuft automatisch. Neue Abhängigkeiten: `webauthn`, `ldap3`, `pyjwt`.

## [1.2.0] – 2026-11-19

### Neu
- **Loki als zusätzlicher Log-Speicher**: Zugriffs- und WAF-Logs aller Nodes gehen auch an
  Loki (Einstellungen › Metriken, Verbindungstest, Puffer bei Ausfall). Loki optional im
  Compose-Stack: `docker compose --profile loki up -d`, `TESSERACT_LOKI_URL=http://loki:3100`
- **Git-Spiegel der Configs** (Einstellungen › Backup): Hosts, Caddy-Configs, IP-Listen und
  Einstellungen lesbar in einem Git-Repository, jede Änderung ein Commit. Anmeldung per Token
  oder SSH-Deploy-Key; ohne Geheimnisse und Personen. Das Image enthält dafür `git` und `ssh`
- **Gäste verlängern ihr Gerät selbst** über `https://<controller>/v` – auf dem Gerät öffnen,
  das noch gültige Zertifikat ist der Ausweis. Ab 30 Tagen vor Ablauf (einstellbar), nach
  einem CA-Wechsel sofort. Abschaltbar unter Einstellungen › Zertifizierungsstelle; der Link
  steht nach der Registrierung auf der Einladungsseite

### Upgrade
- Controller aktualisieren. Die Config wird beim Start neu übertragen (öffentliche Pfade `/v`
  und `/api/renew` für das Selbst-Verlängern). Agents brauchen kein Update.
- Loki ist optional: `docker compose --profile loki up -d` und `TESSERACT_LOKI_URL` setzen.

## [1.1.0] – 2026-11-18

### Neu
- **Nodes per Einzeiler installieren**: `curl -fsSL https://<controller>/install/node.sh | sudo sh
  -s -- --token …` richtet Caddy und Agent ein, zeigt den Fingerabdruck; `--update`,
  `--uninstall`, `--install-docker`, `--registry-token`; bei interner Domain mit
  Prüfsumme und mitgelieferter CA; nutzt vorab eingespielte Images, wenn die Registry fehlt
- **https zum Ziel ohne Zertifikatsprüfung** pro Host – für selbst signierte Zertifikate
  (Proxmox, Unifi, NAS-Oberflächen)
- **Fehlende Caddy-Module** werden beim Speichern erkannt: Ein Host mit WAF oder DNS-01 auf
  einem Node ohne das Modul wird mit verständlicher Meldung abgelehnt, statt dass Caddy später
  die ganze Config verwirft
- **Erreichbarkeit des Ziels vom Node aus**: Bei Agent-Nodes prüft der Agent selbst
  (Agent ≥ 1.1), nicht mehr der Controller
- **Zertifikatsübersicht für alle Nodes**: Agents lesen die Zertifikate ihres Caddy aus
- Aufgaben für Agents über das bestehende Long-Polling (keine eingehende Verbindung nötig)

### Behoben
- Lokal gebaute Images enthielten eine vorhandene `backend/.env` (Entwicklungswerte, z. B.
  ohne Hintergrundaufgaben). Die über GitHub veröffentlichten Images waren nicht betroffen.
  Wer selbst baut: `docker compose up -d --build`
- Nach dem Einrichten der CA fragte Caddy erst nach der nächsten Änderung nach
  Client-Zertifikaten – Agents und Admin-Geräte wurden bis dahin nicht erkannt
- Die Zertifikatsübersicht fragte bei Agent-Nodes den Controller-Rechner statt des Nodes ab

### Upgrade
- Controller und Agents aktualisieren; ältere Agents funktionieren weiter, nur die Prüfung vom
  Node und die Zertifikate des Nodes brauchen Agent 1.1.

## [1.0.0] – 2026-11-18

Erste stabile Version (Phase 0–6 der [Roadmap](docs/roadmap.md)).

### Proxy & Zertifikate
- Proxy-Hosts mit Assistent, Vorab-Prüfungen, Versionierung mit Diff und Zurücksetzen
- Let's Encrypt per HTTP-01 und DNS-01 (Cloudflare), geteilte Wildcard-Zertifikate,
  eigene Zertifikate, Zertifikatsübersicht

### Zugriff
- Eigene CA, ein Client-Zertifikat pro Gerät, mTLS statt VPN, Zugriff pro Pfad und Bereich
- Personen, Gruppen, Zugriffsmatrix, Einladungen mit Bestätigungscode und Admin-Freigabe
- Zugriffsart „Nur aus internen Netzen“, Oberfläche nur mit Admin-Zertifikat
- CA-Wechsel mit Übergang, Geräte verlängern, Ablauf-Erinnerungen

### Sicherheit
- Coraza WAF (OWASP CRS) pro Host und Bereich, IP-Filter, IP-Listen, Auto-Sperre,
  Authelia als Middleware
- Rate-Limits, Sicherheits-Header, strenge CSP, gehärtete Container, keine externen Abrufe
  der Oberfläche

### Multi-Node
- Agent für weitere Nodes: Beitritt per Token, ausgehendes mTLS (auch hinter NAT),
  Config-Verteilung, Abweichungen überschreiben/übernehmen, Modul-Erkennung,
  automatische Erneuerung des Node-Zertifikats

### Beobachtbarkeit
- Zentrale Logs aller Nodes mit Suche und Aktionen, Statistik mit Herkunftskarte,
  unveränderliches Audit-Log mit Prüfsummenkette, Prometheus-Metriken, Grafana-Dashboard,
  Benachrichtigungen per ntfy, E-Mail, Webhook

### Betrieb
- Verschlüsselte Sicherungen (lokal, S3) mit Zeitplan, Test und Wiederherstellen
- Einstellungen und Admin-Passwort über die `.env`
- Veröffentlichte Images für amd64 und arm64
