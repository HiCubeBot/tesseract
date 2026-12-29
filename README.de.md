# Tesseract

[English](README.md) · **Deutsch**

> [!IMPORTANT]
> **Diese Anwendung ist mithilfe von KI entstanden**, und zwar mit
> [Claude Code](https://claude.com/claude-code) von Anthropic.

[![CI](https://github.com/HiCubeBot/tesseract/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HiCubeBot/tesseract/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/HiCubeBot/tesseract)](https://github.com/HiCubeBot/tesseract/releases)
[![Lizenz](https://img.shields.io/github/license/HiCubeBot/tesseract)](LICENSE)

**Eine Oberfläche für alle deine Caddy-Server** – eine Alternative zum Nginx Proxy Manager, mit
**Gerätezertifikaten (mTLS) statt VPN** und eingebauter **Web Application Firewall**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/overview-dark.webp">
  <img src="docs/images/de/overview-light.webp" alt="Tesseract-Übersicht: Verkehr der letzten 24 Stunden, Dienste und Nodes">
</picture>

## Für wen?

Für alle, die Dienste selbst betreiben, zu Hause oder auf ein paar Servern, und

- einige davon mit automatischen Zertifikaten ins Internet stellen wollen,
- andere privat halten, aber unterwegs **ohne VPN-Client** erreichen wollen: Nur freigegebene Geräte
  kommen durch, alle anderen scheitern schon am TLS-Handshake,
- mehrere Server an einer Stelle verwalten wollen, auch hinter NAT,
- sehen wollen, wer worauf zugreift und was abgewiesen wurde.

Die Oberfläche gibt es auf Deutsch und Englisch, auch für das Handy.

## Screenshots

<table>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/hosts-dark.webp">
  <img src="docs/images/de/hosts-light.webp" alt="Proxy-Hosts">
</picture>

**Proxy-Hosts** – öffentlich, nur für freigegebene Geräte oder intern, mit Schutz, Anfragen und Status.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/host-access-dark.webp">
  <img src="docs/images/de/host-access-light.webp" alt="Zugriff pro Host">
</picture>

**Zugriff pro Host** – nur mit Zertifikat, mit öffentlichen Ausnahmen für einzelne Pfade.

</td></tr>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/access-matrix-dark.webp">
  <img src="docs/images/de/access-matrix-light.webp" alt="Zugriffsmatrix">
</picture>

**Zugriffsmatrix** – Freigaben gehen an Gruppen oder Personen und gelten für alle ihre Geräte.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/host-security-dark.webp">
  <img src="docs/images/de/host-security-light.webp" alt="Sicherheit pro Host">
</picture>

**Sicherheit pro Host** – der Weg einer Anfrage durch WAF, Bot-Schutz und Anmeldung.

</td></tr>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/stats-security-dark.webp">
  <img src="docs/images/de/stats-security-light.webp" alt="Statistik">
</picture>

**Statistik** – was abgewiesen wird, wann und von welchen Adressen.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/stats-map-dark.webp">
  <img src="docs/images/de/stats-map-light.webp" alt="Herkunftskarte">
</picture>

**Herkunftskarte** – Anfragen nach Land, Stadt und Netzbetreiber.

</td></tr>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/logs-dark.webp">
  <img src="docs/images/de/logs-light.webp" alt="Zentrale Logs">
</picture>

**Zentrale Logs** – live von allen Nodes, mit dem Grund jeder Ablehnung und dem Gerät dahinter.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/nodes-dark.webp">
  <img src="docs/images/de/nodes-light.webp" alt="Nodes">
</picture>

**Nodes** – weitere Server verbinden sich ausgehend über einen Agent.

</td></tr>
</table>

<table><tr><td width="260" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/de/invite-mobile-dark.webp">
  <img src="docs/images/de/invite-mobile-light.webp" alt="Einladungsseite auf dem Handy" width="240">
</picture>

</td><td valign="top">

**Einladungen per Link** – Gäste öffnen den Link auf dem Handy, geben den Bestätigungscode ein und
installieren ihr persönliches Zertifikat mit einer Anleitung für ihr Gerät. Ohne App, ohne VPN-Client.

Die Screenshots zeigen eine Demo-Instanz mit erfundenen Personen, Domains und Adressen.

</td></tr></table>

## Schnellstart

Du brauchst einen Linux-Server (amd64 oder arm64) mit Docker Compose ≥ 2.24, freie Ports 80 und 443 und
einen DNS-Namen für die Oberfläche.

```bash
mkdir tesseract && cd tesseract
curl -LO https://raw.githubusercontent.com/HiCubeBot/tesseract/main/compose.yaml
curl -L https://raw.githubusercontent.com/HiCubeBot/tesseract/main/.env.example -o .env
```

`.env` anpassen – mindestens:

```ini
TESSERACT_DOMAIN=tesseract.example.com
TESSERACT_ADMIN_PASSWORD=ein-langes-passwort  # mindestens 12 Zeichen
TESSERACT_ACME_EMAIL=admin@example.com
```

Starten:

```bash
docker compose pull
docker compose up -d
```

`https://<TESSERACT_DOMAIN>` öffnen (geht nur über diesen Namen, nicht über die IP-Adresse) und als
`admin` anmelden. Für den Dauerbetrieb in der `.env` mit `TESSERACT_VERSION` eine feste Version aus den
[Releases](https://github.com/HiCubeBot/tesseract/releases) eintragen.

- Wie es weitergeht (Zertifizierungsstelle, Backup, erster Host): [Installation](docs/installation.md#erste-schritte)
- Etwas funktioniert nicht: [Fehlersuche](docs/installation.md#wenn-etwas-nicht-klappt)
- Aktualisieren, auch die `.env`: [Betrieb](docs/operations.md#aktualisieren-upgrade-pfad)
- Weitere Server hinzufügen: [Agent](docs/agent.md#node-hinzufügen)

## Funktionen

**Hosts und Zertifikate**
- Let's Encrypt über HTTP-01 oder DNS-01 (Cloudflare), Wildcard- und eigene Zertifikate
- Verlauf mit Vergleich und Zurücksetzen für jeden Host, Entwürfe, Notizen, Vorschaubilder
- Hosts aus Docker-Labels, automatische DNS-Einträge bei Cloudflare, Übersicht belegter und freier Ports

**Zugriff**
- Eigene Zertifizierungsstelle: ein Zertifikat pro Gerät, Freigaben für Gruppen und Personen
- Einladungen per Link und QR-Code, Gäste können ihre Zertifikate selbst verlängern
- Host-Anmeldung mit gemeinsamem Passwort, TOTP oder Passkey, ohne weitere Software; Authelia geht auch
- Andere Regeln je Pfad und je Netz, z. B. zu Hause ohne Anmeldung

**Schutz**
- Coraza WAF mit dem OWASP Core Rule Set, IP-Filter, automatische Sperren
- Bot-Schutz mit Anubis gegen KI-Crawler und Scraper, verwaltete `robots.txt`
- Warnung bei auffälligen Standorten je Person, auf Wunsch mit vorläufiger Sperre des Geräts

**Mehrere Server**
- Agent mit ausgehender Verbindung, kein offener Admin-Port; Nodes laufen auch ohne Controller weiter
- Erkennt Änderungen, die am Node selbst gemacht wurden, und aktualisiert Nodes aus dem Controller

**Überblick**
- Logs und Statistik aller Nodes: Sicherheit, Traffic, Nutzung je Person, Herkunftskarte
- Einordnung der Absender: Suchmaschinen, KI, Scanner, gefälschte Bots
- Prometheus-Metriken, fertige Grafana-Dashboards, Loki oder VictoriaLogs für lange Aufbewahrung

**Betrieb**
- Uptime-Monitor mit öffentlicher Statusseite, Wartungsmodus und Wartungsfenster
- Benachrichtigungen per E-Mail, Webhook und ntfy
- Verschlüsselte Backups (lokal, S3, Restic), Git-Spiegel der Konfiguration
- Admin-Anmeldung per Passkey oder SSO (OIDC), LDAP-Abgleich, Audit-Log mit Prüfsummenkette
- Datenschutz-Einstellungen: Fristen, gekürzte IP-Adressen, Auskunft und Löschen je Person

Alle Einzelheiten: [Featureliste](docs/features.md)

## Vergleich mit dem Nginx Proxy Manager

| | Tesseract | Nginx Proxy Manager |
|---|---|---|
| Grundlage | Caddy | nginx |
| Let's Encrypt, Wildcards | ja, DNS-01 nur über Cloudflare | ja, DNS-01 über viele Anbieter |
| Private Dienste | Gerätezertifikate, interne Netze, Anmeldung mit Passwort/TOTP/Passkey | Zugriffslisten (Passwort, IP) |
| Web Application Firewall | Coraza mit OWASP-Regeln | nicht enthalten |
| Mehrere Server in einer Oberfläche | ja, über Agents | nein, eine Instanz pro Server |
| Logs und Statistik | in der Oberfläche, für alle Nodes | Logdateien |
| TCP/UDP-Weiterleitung (Streams) | nein | ja |

Wer nur ein paar öffentliche Hosts auf einem Server braucht oder TCP/UDP-Ports weiterleiten will, ist mit
dem Nginx Proxy Manager einfacher dran.

## Optionale Dienste

Zusätzliche Container in derselben Compose-Datei, eingeschaltet über `COMPOSE_PROFILES` in der `.env`:

| Profil | Zweck | In der Vorlage |
|---|---|---|
| `anubis` | Bot-Schutz | an |
| `victorialogs` | Logs länger aufbewahren | an |
| `loki` | wie `victorialogs`, mit Loki | aus |
| `grafana` | Grafana mit fertigen Dashboards | aus |
| `docker` | Hosts aus Docker-Labels anlegen | aus |
| `preview` | Vorschaubilder der Hosts | aus |

Einrichtung: [Deployment](docs/deployment.md#umgebungsvariablen-env)

## Dokumentation

| Dokument | Inhalt |
|---|---|
| [Installation](docs/installation.md) | Schritt für Schritt, erste Schritte, Fehlersuche |
| [Deployment](docs/deployment.md) | Images, Compose, optionale Dienste, GeoIP |
| [Betrieb](docs/operations.md) | Aktualisieren, Sichern, Überwachen, Wartung |
| [Agent](docs/agent.md) | weitere Server hinzufügen und aktualisieren |
| [Admin-Anmeldung](docs/anmeldung.md) | Passkeys, SSO, LDAP |
| [Host-Anmeldung](docs/host-anmeldung.md) | Passwort, TOTP und Passkey pro Host |
| [Standorte](docs/standorte.md) | Warnung bei auffälligem Ortswechsel |
| [Datenschutz](docs/datenschutz.md) | gespeicherte Daten, Fristen, Auskunft und Löschen |
| [Sicherheit](docs/security.md) | Angriffsfläche, Härtung, Geheimnisse |
| [Funktionen](docs/features.md) | vollständige Featureliste |
| [Architektur](docs/architecture.md) | Komponenten, Datenfluss, Sicherheitsmodell |
| [Backend](docs/backend.md) · [Frontend](docs/frontend.md) | Aufbau, Konfiguration, API |
| [Mitarbeit](docs/contributing.md) | Aufbau des Projekts, Entwicklung, Pull Requests |

Außerdem: [Roadmap](docs/roadmap.md) und [Changelog](CHANGELOG.de.md)

## Lizenz

[MIT](LICENSE)
