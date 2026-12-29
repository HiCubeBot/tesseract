# Featureliste

Abgeleitet aus dem Design-Prototyp „Caddy Control“ (`frontend/src/screens`). Die Spalte
**Phase** verweist auf die [Roadmap](roadmap.md).

## 1. Proxy-Hosts (NPM-Ersatz)

| Feature | Beschreibung | Phase |
|---|---|---|
| Host-Liste | Suche nach Domain/Ziel, Filter (Alle / Aktiv / mTLS / Deaktiviert / Entwürfe) und Node; Hosts per Schalter direkt in der Zeile ein- und ausschalten (bleiben gespeichert, gehen nicht an Caddy) | 1 / 1.5 |
| Hosts aus Docker-Labels | Container mit `tesseract.domain` werden zu Hosts (Port, Ziel, Zugriff, interne Netze, Freigaben, WAF, Prüfart per Label). Lokal über einen Socket-Proxy, Agent-Nodes melden ihre Container. Neue Hosts als Entwurf, Label-Änderungen gelten, gestoppte/entfernte Container schalten den Host ab; gekennzeichnet in Liste und Host-Seite | 1.6 |
| Uptime-Monitor | Jede Minute: Node verbunden? Ziel des Hosts erreichbar (vom Node aus)? Ausfall ab dem zweiten Fehlschlag, Vorfälle, Benachrichtigung „Dienst nicht erreichbar“; je Host abschaltbar | 1.17 |
| Wartungsfenster im Monitor | Pro Host wiederkehrende (Wochentage, auch über Mitternacht) und einmalige Zeitfenster mit Notiz und Nachfrist: der Monitor prüft weiter, meldet aber nichts, Ausfälle zählen als Wartung und nicht gegen die Verfügbarkeit; ist der Dienst danach noch aus, wird normal gemeldet. Ortszeit des Controllers (`TESSERACT_TIMEZONE`), auch bei Zeitumstellung. Host-Liste, Betrieb und Statusseite zeigen „Wartung bis …“ | 1.40 |
| Öffentliche Statusseite | Unter Einstellungen › Allgemein einschaltbar (Standard: aus); `/status` ohne Anmeldung: ausgewählte Dienste mit eigenem Namen, Stand und Erreichbarkeit der letzten 90 Tage – ohne Domains und Adressen | 1.17 |
| Wartungsmodus | Pro Host oder für mehrere ausgewählte Hosts: sofort oder geplant (Beginn/Ende), ganzer Host oder nur bestimmte Pfade. Besucher bekommen `503` mit `Retry-After` und einer frei gestaltbaren Wartungsseite (Markdown oder eigenes HTML, Logo und Dateien eingebettet, Countdown, deutsch/englisch, Vorschau). Ausnahmen: Admin-Geräte, freigegebene Geräte des Hosts (mTLS), interne Netze, IP-Listen, Pfade. Vorlagen unter Einstellungen › Wartungsseiten. Der Uptime-Monitor meldet während der Wartung keinen Ausfall, die Statusseite zeigt „Wartung“ | 1.39 |
| Host bearbeiten | Eigene Seite mit Tabs Allgemein · Zugriff · Sicherheit · Statistik · Verlauf; Aktiv-Schalter im Kopf, Vorab-Prüfungen wie beim Anlegen, Nachfrage bei ungespeicherten Änderungen | 1.5 |
| Host-Assistent | 3 Schritte: Domain & Ziel → Zugriff → Prüfen & übertragen | 1 |
| Ziel | Schema (http/https), Ziel-IP/Host und Port, Auswahl des Nodes; bei https optional ohne Prüfung des Zertifikats (selbst signiert) | 1 / 4 / 1.1 |
| Optionen | HTTP→HTTPS-Umleitung, WebSockets, Kompression (gzip/zstd) | 1 |
| DNS-Eintrag automatisch | Beim Anlegen wählbar: Tesseract legt den Eintrag bei Cloudflare an und ändert/löscht ihn mit dem Host. Pro Domain ein Standard – CNAME auf einen Namen (z. B. DDNS) oder A/AAAA auf die öffentlichen IPs des Nodes bzw. eigene IPs, optional über den Cloudflare-Proxy; pro Host änderbar. Fremde Einträge bleiben unangetastet | 1.9 |
| Automatische Vorab-Prüfungen | DNS zeigt auf den gewählten Node (öffentliche IPs pro Node unter Nodes › Bearbeiten), Ziel erreichbar (bei Agent-Nodes vom Node aus geprüft), Domain frei | 1 / 1.1 / 1.4.1 |
| TLS über Let's Encrypt | HTTP-01; DNS-01 (z. B. Cloudflare) für Wildcards/Hosts ohne Port 80 | 1 / 3 |
| Oberfläche per DNS-01 | Mit `TESSERACT_CLOUDFLARE_TOKEN` in der `.env` holt auch die Oberfläche ihr Zertifikat per DNS – ohne Portweiterleitung, auch für Namen nur im Heimnetz | 1.4.2 |
| Geteilte Wildcard-Zertifikate | Wildcard-Zertifikat (z. B. `*.home.beispiel.de`) einmal per DNS-01 holen und für alle passenden Hosts verwenden, die trotzdem eigene Einstellungen haben. Verrät einzelne Hostnamen nicht über die öffentlichen Certificate-Transparency-Logs | 3b |
| Zertifikatsübersicht | Alle Zertifikate an einer Stelle (wie bei NPM): Name(n), Aussteller (Let's Encrypt, ZeroSSL, lokal, eigenes), gültig von/bis, Prüfart (HTTP-01/DNS-01), welche Hosts es nutzen, Status (gültig, läuft bald ab, Fehler beim Erneuern), Node; „Bald ablaufende Zertifikate“ in der Übersicht | 3b |
| Eigene Zertifikate | Zertifikat + Schlüssel hochladen (z. B. von einer Firmen-CA) und Hosts zuordnen; Schlüssel verschlüsselt gespeichert | 3b |
| Entwurf / Export | Host als Entwurf speichern, Konfiguration als JSON ansehen | 1 |
| Versionierung | Jede gespeicherte Änderung wird eine Version; Diff „vorher/nachher“ inkl. Caddy-Config-Ausschnitt | 1 |
| Zurücksetzen | Alte Version wiederherstellen = neue Version, die übertragen wird | 1 |
| Docker-Labels *(niedrige Priorität)* | Hosts automatisch aus Labels von Docker-Containern anlegen (z. B. Domain, Port, Zugriff). Erst nach v1.0 – [HiCubeBot/tesseract#14](https://github.com/HiCubeBot/tesseract/issues/14) | Backlog |

## 2. Zugriff per mTLS (VPN-Alternative)

| Feature | Beschreibung | Phase |
|---|---|---|
| Zugriffsart pro Host | **Öffentlich** (nur Let's Encrypt) oder **Nur freigegebene Geräte (mTLS)** | 2 |
| Zugriffsart „Intern“ | Nur aus internen Netzen (LAN, VPN), zentral unter Einstellungen festgelegt; geprüft wird die echte Verbindungs-IP, kein `X-Forwarded-For`. Fremde sehen nichts – die Verbindung wird ohne Antwort abgebrochen. Zertifikat standardmäßig per DNS-01/Wildcard (kein öffentlicher DNS-Eintrag nötig). Optional zusätzlich „nur Admin-Geräte“ per mTLS. Doku zu Split-DNS und NAT-Loopback | 3b |
| Intern ohne Zertifikat | Pro Host mit „Nur mit Zertifikat“ wählbar: Anfragen aus den internen Netzen kommen ohne Client-Zertifikat durch, von außen gilt die Pflicht weiter (z. B. für Fernseher, Drucker, Apps ohne mTLS). Geprüft wird die echte Verbindungs-IP; ohne Zertifikat gibt es dann „403“ statt Handshake-Abbruch | 1.12 |
| Tesseract selbst darf zugreifen | Pro Host mit Zertifikatspflicht: der Controller kommt mit seinem eigenen Client-Zertifikat durch (z. B. Benachrichtigungen an ntfy hinter Tesseract) – unabhängig von IP und Docker-Netz; Zertifikat erneuert sich selbst | 1.21 |
| Verhalten ohne Zertifikat | Verbindung ablehnen (TLS-Handshake schlägt fehl) **oder** Hinweisseite „Kein Zugang“ (mit Dienst, eigener IP, Zeit und Anfrage-ID für Rückfragen) | 2 |
| Freigaben | An Gruppen und Personen; gelten automatisch für alle Geräte der Person | 2 |
| Zugriffsmatrix | Gruppe/Person × Dienst, unterscheidet „direkt erlaubt“ und „über Gruppe“; Änderungen gesammelt übertragen oder verwerfen | 2 |
| Automatische Aktualisierung | Neues Gerät einer Person → Freigabelisten werden ergänzt und neu übertragen | 2 |
| Zugriff pro Pfad | Pfade eines Hosts einzeln öffentlich oder per mTLS schützen, z. B. `/api/*` frei aus dem Internet, `/admin/*` nur für freigegebene Geräte. Zwei Modi: **Blacklist** (Host öffentlich, gelistete Pfade nur per mTLS) oder **Whitelist** (Host per mTLS, gelistete Pfade öffentlich). Eigene Freigaben pro Pfad möglich (z. B. `/admin/*` nur für Gruppe Admin). Ohne Zertifikat gibt es dort `403` bzw. die Hinweisseite – ein abgelehnter TLS-Handshake ist pro Pfad technisch nicht möglich | 2 |

## 3. Personen, Gruppen & Geräte

| Feature | Beschreibung | Phase |
|---|---|---|
| Personen | Anlegen, bearbeiten, sperren; Gruppenzugehörigkeit; max. Anzahl Geräte | 2 |
| Gruppen | z. B. Familie, Freunde, Gäste, Admin | 2 |
| Geräte | Ein Gerät = ein Client-Zertifikat, gehört genau einer Person | 2 |
| Geräteliste | Suche nach Gerät/Person/Fingerabdruck; Status (aktiv, läuft bald ab, gesperrt); zuletzt gesehen | 2 |
| Zertifikat erneut abrufen | `.p12` und Passwort verschlüsselt aufbewahrt (abschaltbar): unter Geräte jederzeit wieder herunterladen, Passwort anzeigen, Kopie löschen; „Aufs Handy“ per QR-Code (Link 15 Min., 3 Abrufe, ohne Passwort) | 1.22 |
| Gerät sperren / entsperren / verlängern | Einzelnes Zertifikat widerrufen und bei Bedarf wieder freigeben (1.25.1); verlängern ohne neue Registrierung (neue .p12, Freigaben bleiben), Erinnerung 30/7 Tage vorher | 2 / 6 |
| Gäste verlängern selbst | Link `https://<controller>/v` auf dem Gerät öffnen – das noch gültige Zertifikat ist der Ausweis, ohne Einladung und Freigabe. Ab einstellbaren Tagen vor Ablauf (Standard 30), nach einem CA-Wechsel sofort; abschaltbar (Einstellungen › Zertifizierungsstelle) | 1.2 |
| Gültigkeit | Befristet (z. B. 1 Jahr) oder „unbegrenzt“ (begrenzt durch Zwischenzertifikat) | 2 |
| Export gesperrter Zertifikate | Liste der widerrufenen Zertifikate | 2 |
| LDAP-Sync | Personen und Gruppen aus einem LDAP-Verzeichnis übernehmen und regelmäßig abgleichen (Name, E-Mail, Gruppen), Freigaben an LDAP-Gruppen; in LDAP deaktiviert oder entfernt → gesperrt samt Geräten; Vorschau, Vorlagen für OpenLDAP, AD, FreeIPA. Geräte und Zertifikate bleiben in Tesseract | 1.3 |
| Standorte und auffällige Ortswechsel | Je Person Karte, Orte (Ort, Netzbetreiber, Geräte), Verlauf je Gerät × IP × Stunde – aus den Zugriffs-Logs (Geräte) und der Host-Anmeldung (Personen ohne Zertifikat), für SQLite, Loki und VictoriaLogs. Warnung bei unmöglichem Ortswechsel (> 900 km/h, Toleranz für Mobilfunk/VPN), gleichzeitiger Nutzung, neuem Land, neuem Netzbetreiber und Zugriff aus Rechenzentren; Reaktion je Regel: nur anzeigen, benachrichtigen oder Gerät vorläufig sperren (Zertifikat bleibt gültig, Caddy blockt bis zur Freigabe). „Bekannt“ für X Tage, Audit-Log, abschaltbar, Aufbewahrung wie die Logs ([standorte.md](standorte.md)) | 1.42 |

## 4. Einladungen

| Feature | Beschreibung | Phase |
|---|---|---|
| Person einladen (Admin) | Person + Gruppe + Geräteanzahl anlegen, Einladungslink und QR-Code erzeugen | 2 |
| Bestätigungscode | Separat (mündlich/Telefon) mitzuteilen – ein abgefangener Link allein reicht nicht | 2 |
| Freigabe durch Admin | Registrierungsanfrage (Gerät, OS, Code korrekt) annehmen oder ablehnen; Einladung widerrufen | 2 |
| Gast: Gerät registrieren | Geräteerkennung, Schlüssel wird nur für dieses Gerät erzeugt | 2 |
| Gast: Zertifikat installieren | Anleitung je Plattform (iOS, Android, macOS, Windows, Linux), Verbindungstest | 2 |
| Mobile Ansichten | Eigene Handy-Layouts für Registrierung und Installation | 2 |
| Mehrere Geräte | Gleicher Link für weitere Geräte, solange Plätze frei sind | 2 |
| Öffentliche Einladungsseite | Einziger Teil von Tesseract, der ohne Zertifikat erreichbar ist | 2 |

## 5. Sicherheit pro Host

| Feature | Beschreibung | Phase |
|---|---|---|
| Coraza WAF | Aus / Nur protokollieren / Blockieren; OWASP Core Rule Set; Paranoia-Level | 3 |
| Regel-Ausnahmen | Pro Host für Fehlalarme, direkt aus einem Log-Eintrag anlegbar | 3 |
| WAF-Regeln | Katalog aller OWASP-CRS-Regeln (passend zur Version im Caddy-Image, beim Build erzeugt) mit Kategorie, Paranoia-Level, Schweregrad und Treffern (24 h / 7 / 30 Tage); je Regel Hosts, Pfade, betroffene Felder; Regel-IDs überall verlinkt | 1.28 |
| Zentrale und gezielte Ausnahmen | Übersicht aller Ausnahmen mit Kommentar, Urheber und Ablaufdatum; Ausnahme nur für ein Feld (Argument, Header, Cookie) und/oder einen Pfad statt der ganzen Regel; aus dem Log mit Vorschlag | 1.28 |
| Host-Bereiche | Pfade mit abweichenden Regeln (z. B. `/api/*`, `/.well-known/*`): Zugriff mit eigenen Freigaben, WAF, IP-Filter, Authelia – baut auf „Zugriff pro Pfad“ (2.) auf | 3 |
| IP-Filter | Modus Sperren / Nur erlauben; IP, CIDR oder benanntes Netz | 3 |
| Netze | Benannte Netze mit optionaler Notiz (z. B. „Heimnetz“ `192.168.178.0/24`, „IoT“ – VLAN 20, Switch im Keller), ein Netz mit mehreren Bereichen; zentral unter Einstellungen › Integrationen (die früheren IP-Listen) und zusätzlich pro Host. Genutzt für IP-Filter, vertrauenswürdige Proxys, interne Netze und „Sicherheit je nach Netz“ ([#39](https://github.com/HiCubeBot/tesseract/issues/39)) | 1.35 |
| Sicherheit je nach Netz (Erweitert) | Host › Sicherheit, standardmäßig aus: Regeln in fester Reihenfolge Netz → Einstellungen (Zugriff öffentlich / nur mit Zertifikat / gesperrt, Freigaben, WAF-Modus und Paranoia-Level, Host-Anmeldung, Authelia) plus „Alle anderen“ = Einstellungen des Hosts. Erste passende Regel gilt (Client-IP, hinter vertrauenswürdigen Proxys die weitergereichte), Bereiche gelten in jeder Regel weiter; Netz ohne Zertifikatspflicht → Prüfung pro Anfrage statt Handshake-Abbruch. Greifende Regel im Zugriffs-Log (Suche `net:`) ([#39](https://github.com/HiCubeBot/tesseract/issues/39)) | 1.35 |
| Auto-Sperre | z. B. IP für 24 h sperren nach 20 WAF-Treffern in 10 Min. | 3 |
| IP von Hand sperren | IP oder Netz für 1 Stunde bis 1 Jahr oder dauerhaft sperren (bis zum Entsperren); gilt auf allen Nodes | 3 / 1.3.1 |
| Bot-Schutz (Anubis) | Pro Host Proof-of-Work vor dem Dienst gegen KI-Crawler und Scraper, wahlweise nur für bestimmte Pfade; Ausnahme-Pfade für Apps/APIs, Geräte mit Zertifikat, interne Netze und erwünschte Bots ohne Prüfung; ein Anubis je Node (Compose-Profil `anubis`); Grund „Bot-Schutz“ in Logs; eigener Statistik-Reiter „Bot-Schutz“ (geprüft, abgewiesen, bestanden, nie bestanden, Verlauf, Hosts, Länder, Clients, Adressen – 1.30); Docker-Label `tesseract.bot` ([deployment.md](deployment.md#bot-schutz-mit-anubis-optional)) | 1.29 |
| Authelia als Host-Middleware | Optional pro Host: Caddy fragt vor dem Dienst per `forward_auth` eine bestehende Authelia-Instanz. Nutzer, Regeln und Zwei-Faktor pflegt man in Authelia selbst; Tesseract richtet nur die Weiterleitung ein. Schützt nur Hosts, nicht die Tesseract-Oberfläche (siehe Admin-SSO unter 10.) | 3 |
| Host-Anmeldung mit Passkey / Hardware-Token | WebAuthn-Schlüssel gehören zur Person (mehrere, z. B. Haupt- und Ersatz-Token), Einrichten per Einrichtungslink, Entfernen durch Person oder Admin. Pro Host als zweiter Faktor nach dem Passwort oder passwortlos, „TOTP oder Passkey“, Option „nur Hardware-Token“ (gerätegebundene Schlüssel). Gleiche WebAuthn-Grundlage und RP-ID (Controller-Domain) wie die Admin-Passkeys – gilt für Hosts unter allen Domains ([#42](https://github.com/HiCubeBot/tesseract/issues/42)) | 1.34 |
| Host-Anmeldung mit TOTP | TOTP gehört zur Person und gilt für alle Hosts: Einrichten per Einrichtungslink mit QR-Code (Nutzer › Person), 10 Wiederherstellungscodes, Zurücksetzen durch den Admin. Pro Host Passwort, Passwort + TOTP oder nur TOTP; angemeldet sind die freigegebenen Personen. Geheimnis verschlüsselt, Schutz vor Wiederverwendung eines Codes, Bremse pro Person, „Gerät 30 Tage merken“, Person als `Remote-User` an den Dienst ([#41](https://github.com/HiCubeBot/tesseract/issues/41)) | 1.33 |
| Host-Anmeldung durch Tesseract | Host mit einem gemeinsamen Passwort schützen – ohne Authelia: Caddy fragt per `forward_auth` den Controller, Anmeldeseite unter der Controller-Domain (`/h/<id>`), Cookie nur für die Host-Domain, Dauer 1 Stunde bis 30 Tage, Abmelden. Bremse pro IP und Host, Fehlversuche zählen für die Auto-Sperre, Audit-Log; pro Bereich abschaltbar (z. B. `/api`). Schutz gegen CSRF und offene Weiterleitungen ([host-anmeldung.md](host-anmeldung.md), [#40](https://github.com/HiCubeBot/tesseract/issues/40)) | 1.32 |
| robots.txt | Caddy beantwortet `/robots.txt` selbst, noch vor Zertifikat und WAF: Aus (Dienst antwortet), Alles erlauben, Alles verbieten, KI-Crawler verbieten (Liste unter Einstellungen pflegbar), Nur bestimmte Pfade sperren oder eigener Text mit Syntaxprüfung und Vorschau; optional `Sitemap:`; robots.txt des Dienstes als Ausgangspunkt übernehmen. Standard für neue Hosts und „mTLS-Hosts: alles verbieten“ unter Einstellungen; Docker-Label `tesseract.robots` | 1.23 |
| Visualisierung „Weg einer Anfrage“ | Zeigt die Reihenfolge IP-Filter → mTLS → WAF → Bot-Schutz → Authelia → Host-Anmeldung → Dienst | 3 / 1.32 |

## 6. Nodes

| Feature | Beschreibung | Phase |
|---|---|---|
| Node-Übersicht | Kompakte Karten: Standort, Caddy-Version, Hosts (davon öffentlich), letzter Kontakt, Konfigurationsstand, Status (online, offline, lokal geändert, Fehler), Verbindung zum Controller (Adresse aus Sicht des Agents, intern/privat/Internet); Details mit Modulen, Agent-Version, Zertifikat, IPs | 4 / 1.14 |
| Node hinzufügen | Beitritts-Token (30 Min., einmalig) und Installationsbefehl (`curl … /install/node.sh | sudo sh`) – richtet Caddy und Agent auf dem Server ein → Schlüssel-Fingerabdruck vergleichen und im Controller bestätigen | 4 / 1.1 |
| Agent | Erzeugt eigene Schlüssel, baut mTLS-Verbindung zum Controller auf (Long-Polling über HTTPS); kein offener Admin-Port, funktioniert hinter NAT | 4 |
| Config-Abweichung | Erkennt lokale Änderungen (Diff pro Host) – „Mit Controller überschreiben“ oder „Änderung übernehmen“ (gilt bis zur nächsten Übertragung) | 4 |
| Modul-Übersicht | Welche Caddy-Module (Coraza, DNS Cloudflare) je Node vorhanden sind; Hosts, die ein fehlendes Modul brauchen, werden beim Speichern abgelehnt | 4 / 1.1 |
| Offline-Pufferung | Ohne Controller läuft Caddy mit dem letzten Stand weiter; Zugriffs- und WAF-Logs puffert der Agent und liefert sie nach | 4 / 5 |
| Nodes aktualisieren | „Update verfügbar“ je Node, wenn der Agent älter als der Controller ist; mit dem optionalen Updater (Compose-Profil `updater`, `node.sh --updater`) „Aktualisieren“ bzw. „Alle aktualisieren“ aus dem Controller – nacheinander, mit Zurückrollen, wenn sich der neue Agent nicht meldet; sonst der Befehl zum Aktualisieren von Hand. Audit-Log, Benachrichtigungen, Erinnerung nach 3 Tagen ([#30](https://github.com/HiCubeBot/tesseract/issues/30)) | 1.38 |
| Neustart ohne Controller | Startet Caddy auf einem Node neu, lädt es den zuletzt bekannten Stand (`--resume`); fehlt der, lädt ihn der Agent aus seiner eigenen Kopie (`last-config.json`) – ohne Controller | 1.4 |

## 7. Statistik & Logs

| Feature | Beschreibung | Phase |
|---|---|---|
| Sicherheit | Kennzahlen mit Verlauf und Vorzeitraum (Anfragen, Abgelehnt, ohne Zertifikat, Coraza blockiert/nur erkannt, IP-Filter, Fehlanmeldungen), Top-IPs mit Kennzeichen eigene/intern und Sperren, abgelehnte Anfragen pro Stunde, Coraza-Angriffsarten, Top-IPs, Herkunftskarte aller Anfragen mit Filter Alle / Abgelehnt / Angenommen (Kreisfläche = Anzahl, lokale GeoIP-DB, Kartendaten Natural Earth im Build) | 5 / 1.11 |
| Traffic & Leistung | Anfragen, Besucher, Daten (aus/ein), Antwortzeiten (Median/p95), 5xx-Fehler, Kompression – mit Vorzeitraum; Zusammensetzung (Statuscodes, HTTP-Version, Browser/Apps/Bots), Pfade mit Fehlern, Clients mit Namen, Statuscodes, Hosts im Vergleich; gesamter Zeitraum aus dauerhaft aufbewahrten Tageswerten | 5 / 1.16 |
| Betrieb | Summen seit Beginn, Erreichbarkeit der Nodes und Hosts (30 Tage, Tagesbalken), Zertifikate (Erneuerungen, nächste Abläufe), Rekorde, letzte Ausfälle | 1.17 |
| Karte | Zoombare Weltkarte (Städte mit Stadt-Datenbank), Punkte je nach Zoom zusammengefasst; Ranglisten Länder / Städte / Netzbetreiber (ASN); Filter Alle / Abgelehnt / Angenommen; Länder anklickbar (heranzoomen, Anfragen, Abgelehnte, häufigste Ziele, Städte und Netzbetreiber des Landes, Link zu den Logs) | 1.16 / 1.19 |
| Karte überarbeitet | Genauere Grenzen ab Zoom 3 (Natural Earth 50m, kleine Länder wie Luxemburg, Malta, Singapur anklickbar); Länder logarithmisch eingefärbt mit Legende (Darstellung Punkte / Länder / Beides); bei „Alle“ roter Ring für den Anteil der Abgelehnten; Filter nach Host, Link aus Host › Statistik; Stadt oder Netzbetreiber anklicken → häufigste Adressen mit Link zu den Logs und „Sperren“ (IP oder /24 bzw. /64, 24 Stunden); Log-Suche `city:` und `asn:`; Vollbild, Tastatur (Pfeile, +/−, 0, Esc), Tabelle als barrierefreie Alternative, besserer Kontrast im dunklen Design ([#50](https://github.com/HiCubeBot/tesseract/issues/50)) | 1.37 |
| Nutzung | Wer nutzt was (Person × Dienst), Geräte-Aktivität, Heatmap Wochentag × Uhrzeit | 5 |
| Personen in der Nutzung | Unter Statistik › Nutzung zusätzlich: aktive Personen je Tag und Woche (Gerät oder Host-Anmeldung), neue Personen und Geräte, Personen und Geräte ohne Nutzung seit 14/30/90 Tagen (Kandidaten zum Aufräumen), Zertifikate, die in 30 Tagen ablaufen, mit letzter Nutzung, Host-Anmeldungen (Erfolg, Fehlversuche, Faktor), Ranking nach Anfragen bzw. Daten; Filter nach Gruppe ([#53](https://github.com/HiCubeBot/tesseract/issues/53)) | 1.43 |
| Absender der Anfragen | Statistik › Absender und je Host: Einordnung nach Art (KI, Suchmaschine, SEO, Scanner …), Dienst und Firma aus User-Agent, Netzbetreiber und IP-Listen; falsche Kennungen (z. B. unechter Googlebot) und Adressen auf Sperrlisten gekennzeichnet. Listen einzeln einschaltbar, Standard aus | 1.46 |
| Statistik je Person | Nutzer › Person › Statistik: Anfragen und Daten mit Vorzeitraum (Zeitraum aufziehbar), genutzte Dienste mit Anteil und zuletzt, Geräte im Vergleich (System und Browser/App aus dem User-Agent), Heatmap Wochentag × Uhrzeit, Abgelehnte nach Grund, Host-Anmeldungen mit Fehlversuchen und Faktoren, Standorte. Unter „Mein Zugang“ dieselbe Ansicht für die eigene Person. Log-Suche `person:` | 1.43 |
| Zeitraum aufziehen | In den Verlaufsdiagrammen (Host › Statistik, Verkehr, Sicherheit, Bot-Schutz) einen Ausschnitt mit der Maus aufziehen (Touch: lang drücken und ziehen oder zwei Finger). Gilt für die ganze Seite, Chip mit ✕, Zurück und Herauszoomen, Zeitraum in der URL (`?from=…&to=…`). Kurze Ausschnitte in Minuten- bzw. 5-Minuten-Schritten. Klick auf Balken/Punkt → Logs aus genau diesem Fenster. Funktioniert mit SQLite, Loki und VictoriaLogs | 1.41 |
| Statistik pro Host | Tab „Statistik“ je Host: Anfragen, Besucher ohne Bots, Daten (aus/ein), Antwortzeit, 5xx, Kompression – mit Vergleich zum Vorzeitraum und Verlaufslinie; Verlauf mit Vorzeitraum, Abgelehnt nach Grund, Herkunft, Pfade mit Fehlern, abgelehnte IPs mit „Sperren“. In der Hostliste: Anfragen der letzten 24 h mit Verlaufslinie | 1.15 |
| Logs | Live-Ansicht, Suche mit Filtersyntax (`host:git status:403 ip:…`), Detailansicht mit Regel und Meldung, Anomalie-Score (wenn Coraza ihn schreibt), Grund jeder Ablehnung | 5 |
| Aktionen aus Logs | IP sperren (24 h, alle Nodes), Ausnahme für Fehlalarm anlegen, alle Einträge einer IP | 5 |
| Filter | Zeitraum (24 h / 7 / 30 Tage), Node | 5 |
| Loki | Zusätzlicher Log-Speicher: jeder Eintrag geht auch an Loki (Push-API, Labels `node`, `host`, `reason`, Rest als JSON), gepuffert, falls Loki nicht erreichbar ist. Loki optional im Compose-Stack (Profil `loki`), Auswertung in Grafana per LogQL | 1.2 |
| Logs und Statistik aus Loki/VictoriaLogs | Auf Wunsch fragen Log-Ansicht (Suche, Live, Details, Ausnahme aus dem Log) und Statistik den externen Speicher statt SQLite – so weit zurück, wie er aufbewahrt. Gleiche Filtersyntax, übersetzt nach LogQL bzw. LogsQL; Kennzahlen als Aggregat-Abfragen | 1.6 |
| VictoriaLogs | Statt Loki: dieselben Einträge über `/insert/jsonline` (Stream-Felder `job`, `node`, `host`, `reason`, alle anderen Werte als Felder), Mandant `AccountID[:ProjectID]`; optional im Compose-Stack (Profil `victorialogs`), Abfrage mit LogsQL | 1.4 |

## 8. Audit-Log

| Feature | Beschreibung | Phase |
|---|---|---|
| Protokoll | Jede Änderung und jeder abgewiesene Zugriff – wer, wann, was, von welchem Gerät/IP | 1 (Basis) / 5 |
| Unveränderlich | Einzelne Einträge nicht bearbeit-/löschbar, Prüfsumme verkettet mit dem vorherigen Eintrag; mit eingestellter Frist verschwinden nur die ältesten | 5 |
| Filter & Export | Suche, Filter nach Akteur (Admins, System, Gäste, Agents), CSV-Export, Prüfung der Kette | 5 |

## 9. Einstellungen

| Feature | Beschreibung | Phase |
|---|---|---|
| Allgemein | Controller-Domain, Let's-Encrypt-Konto, Standards für alle Nodes | 1 |
| Zertifizierungsstelle | Root-CA offline (z. B. USB-Stick), Geräte-Zwischenzertifikat verschlüsselt auf dem Controller, ECDSA P-384, Root-Zertifikat herunterladen | 2 |
| CA-Wechsel | Neues Zwischenzertifikat mit dem offline aufbewahrten Root-Schlüssel; das alte bleibt vertraut, bis seine Geräte verlängert sind; Warnung, wenn Geräte länger gültig sind als das Zwischenzertifikat; Erinnerung 90/30/7 Tage vorher | 6 |
| CA importieren | Bestehende PKI übernehmen: Root-Zertifikat mit Root-Schlüssel (Tesseract erzeugt das Zwischenzertifikat) oder mit fertigem Zwischenzertifikat samt Schlüssel; ECDSA oder RSA ab 2048 Bit; Prüfung von CA-Merkmalen, Aussteller, Schlüssel und Laufzeit | 1.4 |
| Root-Wechsel | Neue Root erzeugen oder importieren; das alte Zwischenzertifikat bleibt vertraut, solange Geräte oder Nodes daran hängen; Agents erneuern ihr Node-Zertifikat danach von selbst | 1.4 |
| Datenschutz | Checkliste mit automatisch geprüften und von Hand bestätigten Punkten; empfohlene Einstellungen mit Vorschau und Bestätigung; Fristen für Logs, Log-Dateien und Audit-Log (Prüfsummenkette bleibt prüfbar), gekürzte IP-Adressen, maskierte Parameter, Besucherzählung ohne Adresse; Auskunft und Löschen je Person ([datenschutz.md](datenschutz.md), [#72](https://github.com/HiCubeBot/tesseract/issues/72)) | 1.50 |
| Stand der Integrationen | Gotenberg, Anubis, Authelia, Log-Speicher und Cloudflare zeigen, ob sie erreichbar sind, mit Grund und nächstem Schritt; Prüfung beim Speichern, beim Öffnen und auf Knopfdruck, auch vor dem Speichern. Gotenberg, Anubis und Authelia werden je Node geprüft ([#73](https://github.com/HiCubeBot/tesseract/issues/73)) | 1.49 |
| Integrationen | Authelia-Instanz für die Host-Middleware (URL, weitergereichte Header), Netze, vertrauenswürdige Proxys (X-Forwarded-For), Coraza-Standards, Caddy-Module pro Node | 3 |
| Benachrichtigungen | E-Mail, Webhook, ntfy (Token oder Benutzer/Passwort, klare Fehlermeldung bei fehlenden Rechten; mit eigenem Controller-Zertifikat auch an Ziele hinter mTLS-Hosts); Ereignis × Kanal × Stufe (u. a. Node offline, Dienst nicht erreichbar); Bündeln (max. 1× / 15 Min.), Ruhezeit nachts | 5 |
| Metriken | Prometheus-Endpunkt für Controller und alle Nodes, Schutz per Bearer-Token / mTLS / IP-Liste, `prometheus.yml`-Snippet, Grafana-Dashboard (JSON) | 5 |
| Grafana-Dashboards | Dashboards für Prometheus, Loki und VictoriaLogs im Repository (`docker/grafana/`), Variablen für Datenquelle, Node und Host, Sankey „Herkunft → Host → Ergebnis“, Ablauf der Zertifikate, Versionen der Nodes; optionales Grafana im Compose-Stack (Profil `grafana`) mit Provisioning; der Download nutzt dieselben Dateien ([#49](https://github.com/HiCubeBot/tesseract/issues/49)) | 1.36 |
| Git-Spiegel | Hosts, Caddy-Config pro Node, IP-Listen und Einstellungen lesbar in einem Git-Repository (HTTPS-Token oder SSH-Deploy-Key); jede Änderung ein Commit mit den Einträgen aus dem Audit-Log als Nachricht. Ohne Schlüssel, Tokens, Personen und IP-Sperren | 1.2 |
| Backup | Zeitplan (stündlich/täglich/wöchentlich), Ziele lokal, S3-kompatibel und Restic-Repository (1.6), verschlüsselt mit Passphrase (AES-256-GCM, scrypt); Root-Schlüssel nie enthalten; Wiederherstellungstest; Wiederherstellen aus Ziel oder Datei, auch per Kommandozeile | 6 |
| `.env` migrieren | `tesseract env migrate` bringt die `.env` nach einem Update auf den Stand der `.env.example` (auch im Image): eigene Werte bleiben exakt erhalten, unbekannte Variablen in eigenem Abschnitt, Sicherung vorher, Probelauf | 1.27 |

## 10. Admin-Zugang

| Feature | Beschreibung | Phase |
|---|---|---|
| Doppelter Schutz | Admin-UI nur mit Admin-Gerätezertifikat erreichbar, zusätzlich Passwort. Eigene Anmeldung von Tesseract, unabhängig von der Authelia-Middleware für Hosts | 1 (Passwort) / 2 (mTLS) |
| SSO für Admins | Anmeldung an der Admin-Oberfläche über OpenID Connect (Authelia, Keycloak, Authentik, Dex …); Admin über Gruppe oder freigegebene E-Mail. Betrifft nur Administratoren, nicht die Personen mit Zugriff auf Hosts. Das Admin-Gerätezertifikat bleibt Pflicht | 1.3 |
| Passkey | Anmeldung per WebAuthn (Fingerabdruck, Gesicht, Sicherheitsschlüssel) zusätzlich oder statt Passwort; Passwort-Anmeldung abschaltbar | 1.3 |
| Personen per Zertifikat | Einzelne Personen dürfen Tesseract öffnen – nur per Gerätezertifikat, ohne Passwort. Rollen Lesen, Eigene Dienste (nur freigegebene Hosts), Admin; Prüfung bei jeder Anfrage, gesperrte Geräte sofort ohne Zugriff; Audit-Log mit Person und Gerät; Seite „Mein Zugang“ ([anmeldung.md](anmeldung.md#personen-per-gerätezertifikat)) | 1.24 |
| Angemeldet bleiben | 30 Tage pro Gerät | 1 |
| Passwort-Reset | Nur lokal auf dem Controller: `tesseract admin reset` | 1 |

## Oberfläche

| Feature | Beschreibung | Phase |
|---|---|---|
| DNS-Eintrag für die Tesseract-Domain | Damit Nodes den Controller über den Namen finden: CNAME oder A/AAAA (IPs des lokalen Nodes) bei Cloudflare, nie über den Proxy; beim Start und bei neuen Node-IPs nachgezogen | 1.10 |
| Oberfläche nur aus bestimmten Netzen | `TESSERACT_ADMIN_NETWORKS` (Standard alle Netze): aus anderen Netzen bricht Caddy die Verbindung ab, noch vor Anmeldung und Zertifikat. Einladungen und Verlängern bleiben erreichbar, die Agent-Schnittstelle wahlweise (`TESSERACT_AGENT_API_PUBLIC`, Standard an). Kombinierbar mit „Nur mit Admin-Zertifikat“ | 1.7 / 1.10 |
| GeoIP automatisch | `TESSERACT_GEOIP_AUTO=dbip`: Controller holt DB-IP Lite selbst, prüft sie, erneuert monatlich und übernimmt sie ohne Neustart; Stand und „Jetzt aktualisieren“ unter Einstellungen › Metriken, Quellenangabe unter der Karte | 1.8 |
| Zahlen in der Seitenleiste | Anzahl Proxy-Hosts, Nutzer, Geräte und Nodes neben den Menüpunkten | 1.14 |
| Übersicht | Kennzahlen mit Verlauf (Anfragen, Abgelehnt, Hosts, Nodes, Geräte, Zertifikate), Verkehr der letzten 24 h, Dienste mit Zustand, Hinweise bei Ausfällen, Abweichungen und Anfragen; Nodes, ablaufende Zertifikate, Sperren, Ereignisse | 1 / 1.18 |
| Mehrsprachig (Deutsch, Englisch) | Sprache nach Browser, einstellbar unter Profil und auf der Anmeldeseite; Zahlen, Daten und Länder in der gewählten Sprache; API-Fehler übersetzt; öffentliche Seiten nach Browser-Sprache, Kein-Zugang-Seite nach `Accept-Language`; Benachrichtigungen in einstellbarer Sprache. Weitere Sprachen per Übersetzungsdatei ([frontend.md](frontend.md#mehrsprachigkeit-i18n)) | 1.25 |
| Hosts direkt öffnen | Symbol neben der Domain in Hostliste, Übersicht und Host-Kopf öffnet den Dienst in einem neuen Tab | 1.44 |
| Port-Übersicht | „Ports“ auf der Seite Proxy-Hosts: belegte Ports je Server aus Hosts (auch deaktivierte und Entwürfe), von Hand reservierten Ports und veröffentlichten Docker-Ports (wo die Docker-Anbindung aktiv ist); Suche und Vorschlag für einen freien Port, der vorher kurz am Server geprüft wird. Beim Anlegen und Bearbeiten warnt eine Prüfung, wenn ein anderer Host dieselbe Adresse mit demselben Port nutzt. `localhost` und Container-Namen zählen je Node | 1.48 |
| Hostliste sortieren | Klick auf den Spaltenkopf sortiert nach Domain, Ziel, Node, Zugriff, Anfragen oder Status (nicht erreichbare zuerst), ein zweiter Klick kehrt um; IP-Adressen und Ports nach Zahlenwert. Die Auswahl merkt sich der Browser, auf dem Handy über „Sortieren nach“ | 1.47 |
| Notizen zu Hosts | Kurze Stichpunkte je Host (Host › Allgemein), nur Anzeige: keine Version, keine Übertragung, Änderungen im Audit-Log; in der Hostliste als Symbol mit Tooltip und durchsuchbar | 1.44 |
| Vorschaubild der Hosts | Optionaler Dienst (Gotenberg, Compose-Profil `preview`) nimmt das Ziel täglich und auf Knopfdruck auf, auf weiteren Nodes über den Agent; eigenes Netz ohne Zugang zur Admin-API von Caddy | 1.45 |
| Heller und dunkler Modus | Folgt der Systemeinstellung; einstellbar unter Profil (Wie System, Hell, Dunkel), pro Browser gemerkt | 1.5 / 1.26 |
| Favicon | Logo als SVG-Icon für Tab und Lesezeichen | 1.5 |
| Mobile Ansicht | Ganzes Control Panel auf Handy und Tablet: Menüknopf statt Seitenleiste, Tabellen als Karten, Reiter zum Wischen, Diagramme und Karte per Antippen, Touch-Flächen ab 44 px ([#37](https://github.com/HiCubeBot/tesseract/issues/37)) | 1.31 |
