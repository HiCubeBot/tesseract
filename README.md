# Tesseract

**English** · [Deutsch](README.de.md)

> [!IMPORTANT]
> **This application was created with the help of AI**, using
> [Claude Code](https://claude.com/claude-code) by Anthropic.

[![CI](https://github.com/HiCubeBot/tesseract/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/HiCubeBot/tesseract/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/HiCubeBot/tesseract)](https://github.com/HiCubeBot/tesseract/releases)
[![License](https://img.shields.io/github/license/HiCubeBot/tesseract)](LICENSE)

**One web interface for all your Caddy servers** – an alternative to Nginx Proxy Manager, with
**device certificates (mTLS) instead of a VPN** and a built-in **web application firewall**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/overview-dark.webp">
  <img src="docs/images/en/overview-light.webp" alt="Tesseract overview: traffic of the last 24 hours, services and nodes">
</picture>

## Who is it for?

For people who host services themselves, at home or on a few servers, and want to

- publish some of them on the internet with automatic certificates,
- keep others private, but reachable on the go **without a VPN client**: only approved devices get
  through, everyone else already fails at the TLS handshake,
- manage several servers in one place, even behind NAT,
- see who accesses what and what was blocked.

The web interface is available in English and German and works on phones.

## Screenshots

<table>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/hosts-dark.webp">
  <img src="docs/images/en/hosts-light.webp" alt="Proxy hosts">
</picture>

**Proxy hosts** – public, for approved devices only or internal, with protection, requests and status.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/host-access-dark.webp">
  <img src="docs/images/en/host-access-light.webp" alt="Access per host">
</picture>

**Access per host** – certificate required, with public exceptions for individual paths.

</td></tr>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/access-matrix-dark.webp">
  <img src="docs/images/en/access-matrix-light.webp" alt="Access matrix">
</picture>

**Access matrix** – grants go to groups or people and apply to all of their devices.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/host-security-dark.webp">
  <img src="docs/images/en/host-security-light.webp" alt="Security per host">
</picture>

**Security per host** – the path of a request through WAF, bot protection and sign-in.

</td></tr>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/stats-security-dark.webp">
  <img src="docs/images/en/stats-security-light.webp" alt="Statistics">
</picture>

**Statistics** – what gets blocked, when, and from which addresses.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/stats-map-dark.webp">
  <img src="docs/images/en/stats-map-light.webp" alt="Origin map">
</picture>

**Origin map** – requests by country, city and network operator.

</td></tr>
<tr><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/logs-dark.webp">
  <img src="docs/images/en/logs-light.webp" alt="Central logs">
</picture>

**Central logs** – live from all nodes, with the reason for every rejection and the device behind it.

</td><td width="50%" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/nodes-dark.webp">
  <img src="docs/images/en/nodes-light.webp" alt="Nodes">
</picture>

**Nodes** – further servers connect outbound through an agent.

</td></tr>
</table>

<table><tr><td width="260" valign="top">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/invite-mobile-dark.webp">
  <img src="docs/images/en/invite-mobile-light.webp" alt="Invitation page on a phone" width="240">
</picture>

</td><td valign="top">

**Invitations by link** – guests open the link on their phone, enter the confirmation code and
install their personal certificate with a guide for their platform. No app, no VPN client.

The screenshots show a demo instance with made-up people, domains and addresses.

</td></tr></table>

## Quick start

You need a Linux server (amd64 or arm64) with Docker Compose ≥ 2.24, free ports 80 and 443, and a DNS
name for the web interface.

```bash
mkdir tesseract && cd tesseract
curl -LO https://raw.githubusercontent.com/HiCubeBot/tesseract/main/compose.yaml
curl -L https://raw.githubusercontent.com/HiCubeBot/tesseract/main/.env.example -o .env
```

Edit `.env` – at least:

```ini
TESSERACT_DOMAIN=tesseract.example.com
TESSERACT_ADMIN_PASSWORD=a-long-password      # at least 12 characters
TESSERACT_ACME_EMAIL=admin@example.com
```

Start it:

```bash
docker compose pull
docker compose up -d
```

Open `https://<TESSERACT_DOMAIN>` (it only works via this name, not via the IP address) and sign in as
`admin`. For regular operation, set `TESSERACT_VERSION` in `.env` to a fixed version from the
[releases](https://github.com/HiCubeBot/tesseract/releases).

- What to do next (certificate authority, backup, first host): [Installation](docs/en/installation.md#first-steps)
- Something does not work: [Troubleshooting](docs/en/installation.md#if-something-does-not-work)
- Updating, including `.env`: [Operations](docs/en/operations.md#updating-upgrade-path)
- Adding further servers: [Agent](docs/en/agent.md#adding-a-node)

## Features

**Hosts and certificates**
- Let's Encrypt via HTTP-01 or DNS-01 (Cloudflare), wildcard and custom certificates
- History with comparison and restore for every host, drafts, notes, preview images
- Hosts from Docker labels, automatic DNS records at Cloudflare, overview of used and free ports

**Access**
- Own certificate authority: one certificate per device, grants for groups and people
- Invitations by link and QR code, guests can renew their certificates themselves
- Host sign-in with shared password, TOTP or passkey, without additional software; Authelia works too
- Different rules per path and per network, e.g. no sign-in at home

**Protection**
- Coraza WAF with the OWASP Core Rule Set, IP filter, automatic bans
- Bot protection with Anubis against AI crawlers and scrapers, managed `robots.txt`
- Warnings about unusual locations per person, up to suspending the device

**Several servers**
- Agent with an outbound connection, no open admin port; nodes keep running without the controller
- Detects configuration changes made on the node, updates nodes from the controller

**Overview**
- Logs and statistics from all nodes: security, traffic, usage per person, origin map
- Classification of senders: search engines, AI, scanners, fake bots
- Prometheus metrics, ready-made Grafana dashboards, Loki or VictoriaLogs for long retention

**Operations**
- Uptime monitor with public status page, maintenance mode and maintenance windows
- Notifications by email, webhook and ntfy
- Encrypted backups (local, S3, Restic), Git mirror of the configuration
- Admin sign-in with passkey or SSO (OIDC), LDAP sync, audit log with checksum chain
- Privacy settings: time limits, shortened IP addresses, data export and erasure per person

All details: [feature list](docs/en/features.md)

## Compared with Nginx Proxy Manager

| | Tesseract | Nginx Proxy Manager |
|---|---|---|
| Basis | Caddy | nginx |
| Let's Encrypt, wildcards | yes, DNS-01 only via Cloudflare | yes, DNS-01 via many providers |
| Private services | device certificates, internal networks, sign-in with password/TOTP/passkey | access lists (password, IP) |
| Web application firewall | Coraza with OWASP rules | not included |
| Several servers in one interface | yes, via agents | no, one instance per server |
| Logs and statistics | in the web interface, for all nodes | log files |
| TCP/UDP forwarding (streams) | no | yes |

If you only need a few public hosts on one server or want to forward TCP/UDP ports, Nginx Proxy Manager
is the simpler choice.

## Optional services

Additional containers in the same Compose file, switched on via `COMPOSE_PROFILES` in `.env`:

| Profile | Purpose | In the template |
|---|---|---|
| `anubis` | bot protection | on |
| `victorialogs` | store logs for longer | on |
| `loki` | like `victorialogs`, with Loki | off |
| `grafana` | Grafana with ready-made dashboards | off |
| `docker` | create hosts from Docker labels | off |
| `preview` | preview images of the hosts | off |

Setup: [Deployment](docs/en/deployment.md#environment-variables-env)

## Documentation

| Document | Content |
|---|---|
| [Installation](docs/en/installation.md) | step by step, first steps, troubleshooting |
| [Deployment](docs/en/deployment.md) | images, Compose, optional services, GeoIP |
| [Operations](docs/en/operations.md) | updating, backup, monitoring, maintenance |
| [Agent](docs/en/agent.md) | adding and updating further servers |
| [Admin sign-in](docs/en/anmeldung.md) | passkeys, SSO, LDAP |
| [Host sign-in](docs/en/host-anmeldung.md) | password, TOTP and passkey per host |
| [Locations](docs/en/standorte.md) | warnings about unusual location changes |
| [Privacy](docs/en/datenschutz.md) | stored data, time limits, data export and erasure |
| [Security](docs/en/security.md) | attack surface, hardening, secrets |
| [Features](docs/en/features.md) | complete feature list |
| [Architecture](docs/en/architecture.md) | components, data flow, security model |
| [Backend](docs/en/backend.md) · [Frontend](docs/en/frontend.md) | structure, configuration, API |
| [Contributing](docs/en/contributing.md) | project layout, development, pull requests |

Also: [changelog](CHANGELOG.md) and [roadmap](docs/roadmap.md) (German)

## License

[MIT](LICENSE)
