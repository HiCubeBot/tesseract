# Deployment

[Deutsch](../deployment.md) · **English**

## Images

Published as `ghcr.io/hicubebot/<image>:<version>` (amd64, arm64) for every version tag
(`.github/workflows/release.yml`); `compose.yaml` uses them with `TESSERACT_VERSION`
(default `latest`).

| Image | Source | Content |
|---|---|---|
| `tesseract` | `Dockerfile` (repository root) | Multi-stage: builds the Svelte frontend (Node 22), installs the backend with uv, runs on `python:3.13-slim` as a non-root user. Serves the UI under `/` and the API under `/api`. |
| `tesseract-agent` | `agent/Dockerfile` (context `agent/`) | Agent for further nodes, Python 3.13 as a non-root user. See [agent.md](agent.md). |
| `tesseract-caddy` | `docker/caddy/Dockerfile` | Caddy 2.11, built with `xcaddy` including `coraza-caddy` (WAF) and `caddy-dns/cloudflare` (DNS-01). |

## Compose stack

```bash
cp .env.example .env
docker compose up -d --build
docker compose logs -f
```

- `tesseract` – controller on port 8000, internal network only.
- `caddy` – publishes 80/443 (including HTTP/3) and proxies the controller domain to the
  controller. The admin API (port 2019) is only reachable in the internal network and is
  **not** published.

The bundled `docker/caddy/Caddyfile` only applies to the very first start. After that, the
controller transfers the complete config as JSON via the admin API. Caddy runs with `--resume`
and, after a restart, continues with the last loaded config (stored in `caddy-config`).

The admin password comes from `TESSERACT_ADMIN_PASSWORD` in `.env`. If it is empty, a random
password is printed to the log on first start (the log is in German; “Erster Start” means
“first start”):

```bash
docker compose logs tesseract | grep "Erster Start"
```

### First steps after starting

1. Sign in – with `TESSERACT_ADMIN_PASSWORD` from `.env` or, if none is set, with the random
   password from the log (then change it in the settings).
2. Set up **Settings › Certificate authority** and store the root key offline.
3. Under **Users**, create a person for yourself in the `Admin` group, issue your device
   directly and install the `.p12`.
4. Open the web interface on this device – the sign-in page confirms that it recognised an
   admin device.
5. Turn on **Settings › General › Access to the interface**. From now on, the web interface can
   only be reached with an admin certificate; the invitation page `/e/…` stays public.

Emergency exit if the admin device is lost:

```bash
docker compose exec tesseract tesseract admin mtls off
```

### Backing up

What matters is the volume `tesseract-data` (database) **and** the file `secret.key` in it –
without it, the key of the intermediate certificate cannot be decrypted. The root key is not on
the server; you downloaded it during setup.

### Volumes

| Volume | Content |
|---|---|
| `tesseract-data` | controller data (`/data`): database, CA intermediate certificate, backups |
| `caddy-data` | ACME accounts and certificates |
| `caddy-config` | config saved by Caddy |
| `caddy-logs` | access log and WAF hits (`waf.log`) – Caddy writes, the controller reads |

### Environment variables (`.env`)

Template with all settings: [`.env.example`](../../.env.example) → `cp .env.example .env`.
The controller gets all `TESSERACT_*` variables from `.env` (`env_file` in `compose.yaml`);
whatever is listed under `environment:` belongs to the stack and takes precedence.

**Compose profiles** – additional services, set in `.env` via `COMPOSE_PROFILES` (default in the
template: `anubis,victorialogs`). `docker compose up -d` is then always enough:

| Profile | Service |
|---|---|
| `anubis` | bot protection (proof of work against AI crawlers and scrapers), see below |
| `victorialogs` | log store for long retention (less RAM than Loki) – already connected in the template |
| `loki` | log store for Grafana (instead of `victorialogs`) |
| `grafana` | Grafana with ready-made dashboards, together with `loki` or `victorialogs` |
| `preview` | preview images of the hosts (Chromium in Gotenberg), see below |
| `docker` | socket proxy (read-only) for hosts from Docker labels |

Empty = only Tesseract and Caddy. For a one-off start you can also use
`docker compose --profile loki up -d`.

| Variable | Meaning |
|---|---|
| `TESSERACT_DOMAIN` | domain of the controller UI (default `localhost`) |
| `TESSERACT_LOG_LEVEL` | log level of the controller |
| `TESSERACT_TIMEZONE` | time zone for the monitor's maintenance windows, e.g. `Europe/Berlin` (default UTC) |
| `TESSERACT_ADMIN_NETWORKS` | networks the web interface can be reached from (default: all). Public pages for guests stay reachable; the interface for nodes depends on `TESSERACT_AGENT_API_PUBLIC` (default: reachable) |
| `TESSERACT_ADMIN_USERNAME` · `TESSERACT_ADMIN_PASSWORD` (or `…_FILE`) | admin access. If a password is set, it applies on every start and is locked in the web interface |
| `TESSERACT_CLOUDFLARE_TOKEN` (or `…_FILE`) | Cloudflare token for DNS-01 – the web interface then also gets its certificate via DNS (no port forwarding). Locked in the web interface |
| `TESSERACT_ACME_EMAIL` · `TESSERACT_LOGS_DAYS` · `TESSERACT_INTERNAL_NETWORKS` · `TESSERACT_TRUSTED_PROXIES` | fix settings of the web interface – applied on every start, the web interface points this out. Empty = not fixed, the web interface decides |
| `TESSERACT_SECRET_KEY` | master key (otherwise `secret.key` in the data volume) |
| `TESSERACT_SESSION_HOURS` · `TESSERACT_SESSION_REMEMBER_DAYS` · `TESSERACT_GEOIP_DB` | see [backend.md](backend.md#configuration) |

All other controller variables: [backend.md](backend.md#configuration).

## Further nodes

Further nodes only get `tesseract-caddy` and the agent. Template:
[`docker/node/compose.yaml`](../../docker/node/compose.yaml), procedure in [agent.md](agent.md).

```bash
docker build -t tesseract-caddy:dev docker/caddy
docker build -t tesseract-agent:dev agent
```

- The node only needs **outbound** HTTPS to the controller domain. It opens ports 80/443 only
  for its own hosts.
- For WAF hits and requests of the nodes to reach logs, statistics and the auto-ban, the
  controller needs `TESSERACT_CADDY_WAF_LOG` and `TESSERACT_CADDY_ACCESS_LOG` (already set in the
  Compose stack). The same paths end up in the config of every node; the agent reads them via
  `TESSERACT_AGENT_WAF_LOG` and `TESSERACT_AGENT_ACCESS_LOG`.

## Bot protection with Anubis (optional)

[Anubis](https://github.com/TecharoHQ/anubis) gives browsers a short proof-of-work challenge
before they reach the service. Visitors hardly notice it, while AI crawlers and scrapers become
expensive to run or are rejected. One Anubis container per node checks requests for all hosts of
that node (subrequest mode, Caddy asks via `forward_auth`).

In the controller stack the `anubis` profile is already enabled in the template
(`COMPOSE_PROFILES=anubis,victorialogs` in `.env`). On further nodes with protected hosts, set
`COMPOSE_PROFILES=anubis` in their `.env` – or once:

```bash
docker compose --profile anubis up -d
```

1. Enter the address under Settings › Integrations › Bot protection: `http://anubis:8923`
   (applies to all nodes – the container has the same name everywhere).
2. Per host under Security › “Turn on bot protection”, optionally only for certain paths.
3. **Exceptions** for apps without a browser (Bitwarden, Home Assistant, WebDAV, feeds, APIs):
   enter their paths under “Never under these paths”. Devices with an approved certificate, the
   internal networks (can be turned off) and wanted bots by user agent also skip the check.

- Order: IP filter → certificate → WAF → bot protection → Authelia → service.
- Policy: Anubis' default policy (reject known bad bots, let good search engines through,
  challenge browsers), included in the Compose file – with `DENY: 403`, because with
  `forward_auth` Anubis' default of 200 would mean “let through”.
- `.env`: `ANUBIS_DIFFICULTY` (default 4), `ANUBIS_KEY` (64 hex characters,
  `openssl rand -hex 32`, so that passed challenges survive a restart), `ANUBIS_VERSION`.
- If a host is protected but no Anubis address is set or Anubis is unreachable, the host answers
  with an error instead of being unprotected – better closed than open.
- Statistics › Bot protection shows how many requests were challenged, rejected and passed, and
  who never passed, plus history, hosts, countries, clients and addresses; in the log the reason
  is “Bot protection”.

## IP lists for classification (optional)

Under Settings › Integrations you can enable lists that Statistics › Senders uses to verify bots
and mark suspicious addresses. They are off by default: without a selection, no request leaves the
server. The controller downloads the lists daily to `<data_dir>/ipfeeds/` and only compares
locally – visitors' addresses never leave the server.

If a DNS filter blocks the providers, allow these: `developers.google.com`, `www.bing.com`,
`search.developer.apple.com`, `duckduckgo.com`, `openai.com`, `www.perplexity.ai`,
`index.commoncrawl.org`, `www.spamhaus.org`, `raw.githubusercontent.com`, `lists.blocklist.de`,
`check.torproject.org`.

## Preview images of the hosts (optional)

[Gotenberg](https://gotenberg.dev) opens a host's target in Chromium and returns an image, shown
under Host › General. It is renewed daily and on demand.

1. Start the `preview` profile (append it to `COMPOSE_PROFILES` in `.env` or run
   `docker compose --profile preview up -d`).
2. Enter `http://gotenberg:3000` under Settings › Integrations › Preview images.
3. Start the same profile on further nodes. There, the agent (1.45.0 or later) takes the images
   with the Gotenberg on its own node (`TESSERACT_AGENT_PREVIEW_URL`, already set in the template).
   Older installations need the new `compose.yaml` for this.

- The image is taken directly at the target, without Caddy and without signing in. It shows what
  the service displays without a sign-in – often its sign-in page.
- Some services reject requests via the IP address (e.g. “trusted domains” in Nextcloud); the
  image then shows their notice.
- Gotenberg runs in its own network without access to Caddy's admin API. Targets that can only be
  reached by container name also need the `preview` network.
- Services that immediately open a browser sign-in dialog (basic auth) cannot be captured
  (`ERR_INVALID_AUTH_CREDENTIALS`).
- If a capture fails (including server errors 5xx), the last image stays and the reason is shown
  below it.
- The images are not part of the backup.

## GeoIP (optional)

For countries in logs, statistics and on the origin map, the controller needs a database in
`.mmdb` format. Lookups are local only – no IP address leaves the server.

**Easiest way – automatic:** in `.env`

```
TESSERACT_GEOIP_AUTO=dbip
```

The controller then downloads “IP to Country Lite” from DB-IP (no account needed), checks the
file, stores it under `/data/geoip/` and uses it without a restart. It checks every 6 hours and
downloads the new edition once a month; if that fails, the existing database stays in use. Status
and “Update now” are under Settings › Metrics › Logs. This makes an outgoing connection and is
therefore off by default.

More detail on the map (Statistics › Map):

| Value | Database | Size | Result |
|---|---|---|---|
| `dbip` | IP to Country Lite | ~8 MB | countries |
| `dbip-city` | IP to City Lite | ~130 MB | countries, cities, points on the map |
| plus `+asn`, e.g. `dbip+asn` | IP to ASN Lite | ~10 MB | network operators (Telekom, Hetzner, Amazon …) |

You can use your own ASN file (e.g. GeoLite2-ASN) with `TESSERACT_GEOIP_ASN_DB`. Cities and
network operators are stored when logs arrive – older entries stay without them.

If a DNS filter runs in your network (Pi-hole, AdGuard Home), `download.db-ip.com` must be
allowed there – some block lists include the domain. Otherwise the settings report that DB-IP is
unreachable.

Or manually as a file:

**Option 1 – DB-IP “IP to Country Lite” (no account):** new every month, licence CC BY 4.0
(attribution “IP Geolocation by DB-IP” if you share evaluations).
Overview: <https://db-ip.com/db/download/ip-to-country-lite>

```bash
mkdir -p geoip
curl -L https://download.db-ip.com/free/dbip-country-lite-$(date +%Y-%m).mmdb.gz | gunzip > geoip/country.mmdb
```

**Option 2 – MaxMind GeoLite2-Country (free account):** create an account at
<https://www.maxmind.com/en/geolite2/signup>, generate a licence key and download
`GeoLite2-Country.mmdb` (or automatically with `geoipupdate`). MaxMind's GeoLite2 licence
applies.

Mount it (e.g. in a `compose.override.yaml`), then run `docker compose up -d`:

```yaml
services:
  tesseract:
    environment:
      TESSERACT_GEOIP_DB: /geoip/country.mmdb
    volumes:
      - ./geoip:/geoip:ro
```

Renew the database every few weeks (same file name, restart the controller). With
`TESSERACT_GEOIP_AUTO`, the automatically downloaded file takes precedence; `TESSERACT_GEOIP_DB`
only applies until it has been loaded for the first time. Countries exist only for public
addresses; private and local IPs stay without a country.
