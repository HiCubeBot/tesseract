# Backend (controller)

[Deutsch](../backend.md) · **English**

Python 3.13 · FastAPI · SQLAlchemy 2 + Alembic (SQLite) · argon2 · managed with [uv](https://docs.astral.sh/uv/).

## Starting

```bash
cd backend
cp .env.example .env      # reload on, cookie without HTTPS, data in backend/data
uv sync
uv run tesseract          # controller on :8000
```

On the **first start**, the controller creates the admin `admin` with a random password and writes it **once to the
log** – unless `TESSERACT_ADMIN_PASSWORD` is set: then this password applies on every start (also for an existing admin,
sessions are ended), and the web interface offers no password change. Forgot the password? Only locally on the
controller:

```bash
uv run tesseract admin reset                               # development
docker compose exec tesseract tesseract admin reset        # container
```

This sets a new random password and ends all sessions.

API documentation (Swagger): <http://127.0.0.1:8000/api/docs>

## Structure

```
backend/
  pyproject.toml          dependencies, Ruff and pytest configuration
  uv.lock                 locked versions (check in!)
  src/tesseract/
    __init__.py           version, entry point `tesseract`
    cli.py                serve · admin reset · db upgrade …
    config.py             settings (env prefix TESSERACT_)
    app.py                create_app(): API under /api, optionally frontend under /
    bootstrap.py          start: migrations, first admin, local node
    auth.py               passwords, sessions, sign-in throttling
    audit.py              audit entries, checksum chain
    deps.py               FastAPI dependencies (database session, signed-in admin)
    services.py           hosts, versions, settings, applying to nodes
    pki.py                root, intermediate certificate, client certificates, PKCS#12
    identity.py           set up the CA, issue and revoke devices
    secretbox.py          encryption of secrets (AES-GCM) with the master key
    nodes.py              nodes with an agent: joining, status, drift, module detection
    logs.py               read access/WAF logs, match WAF, GeoIP, search
    stats.py              statistics from the logs
    metrics.py            Prometheus text, grafana.py: dashboards
    notify.py             notifications (ntfy, webhook, email)
    checks.py             preliminary checks (domain free, DNS, target reachable)
    integrations.py       status of the connected services
    privacy.py            privacy: time limits, data export, erasure
    caddy/
      config.py           generates a node's complete Caddy JSON config
      client.py           POST /load to the Caddy admin API
    db/
      models.py           data model
      migrations/         Alembic (migrations run automatically on start)
    api/                  routers: health, auth, audit …
  tests/                  pytest (separate SQLite database per test)
```

## Sign-in & sessions

- `POST /api/auth/login` → session cookie `tesseract_session` (HttpOnly, SameSite=Strict, Secure except with
  `TESSERACT_COOKIE_SECURE=false`). The database only contains the SHA-256 of the token.
- Without “stay signed in” the session lasts 12 h as a browser cookie, with it 30 days.
- After 5 failed attempts in 5 minutes, the IP is throttled for the rest of the window (`429`).
- Changing the password (`POST /api/auth/password`) ends all sessions.
- Sign-ins, failed attempts and password changes are recorded in the audit log.

## API (phase 1)

All endpoints except `/api/health`, `/api/auth/login` and the public pages (see [security.md](security.md#attack-surface))
need a session.

| Method & path | Purpose |
|---|---|
| `POST /api/auth/login` · `POST /api/auth/logout` · `GET /api/auth/me` | sign-in |
| `POST /api/auth/password` | change password (ends all sessions) |
| `GET /api/hosts` · `POST /api/hosts` | list / create hosts (`draft: true` = save only) |
| `GET/PUT/DELETE /api/hosts/{id}` | read / change / delete a host – every change is applied |
| `POST /api/hosts/check` | preliminary checks for domain and target |
| `POST /api/hosts/preview` | Caddy route that would be generated for a host |
| `GET /api/hosts/{id}/versions[/{v}]` | history with changes, Caddy route before/after |
| `POST /api/hosts/{id}/versions/{v}/restore` | restore a version (= new version) |
| `GET /api/nodes` · `GET /api/nodes/{id}/config` · `POST /api/nodes/{id}/apply` | nodes, generated config, apply again (agent nodes: set desired state) |
| `GET/PUT /api/settings/general` | Let's Encrypt email and other general settings (from 1.4.1 public IPs belong to the node: `PUT /api/nodes/{id}` with `public_ips`) |
| `GET /api/audit` | audit log (`q`, `limit`, `before_id`) |

### Saving & applying

1. A change is saved with a new version and an audit entry.
2. The controller generates the **complete** config of the affected node (`caddy/config.py`) and loads it via
   `POST /load`. Caddy checks it and keeps the old one if there are errors.
3. If that fails, the change stays saved; the node shows the error and “not in sync” until
   `POST /api/nodes/{id}/apply` succeeds.

On start, the controller applies the config to all nodes once (with retries in case Caddy starts later). The controller
domain (`TESSERACT_CONTROLLER_DOMAIN`) always gets its own route so that the controller does not lock itself out.

## Certificate authority (phase 2)

- `POST /api/ca/setup` creates the root CA (ECDSA P-384, 10 years) and the device intermediate certificate (3 years). The
  response contains the **root key encrypted with the passphrase** – the controller does not store it.
- The key of the intermediate certificate is AES-GCM-encrypted in the database. The master key comes from
  `TESSERACT_SECRET_KEY` or is created as `secret.key` in the data directory. **Without it, the CA is unusable after a
  restore** – back it up separately from the database.
- Devices get ECDSA P-256 certificates (EKU clientAuth). The key is generated when issuing and delivered as a `.p12`
  (3DES/SHA1 for maximum compatibility) with a password. With “Keep certificates” (`device_keep_p12`, default) both stay
  encrypted in the database, otherwise they are not stored.
- The fingerprint (SHA-256 over DER, hex) equals Caddy's `{http.request.tls.client.fingerprint}`.

| Method & path | Purpose |
|---|---|
| `GET /api/ca` · `POST /api/ca/setup` · `GET /api/ca/root.pem` | status, setup, root certificate |
| `GET/POST /api/groups` · `PUT/DELETE /api/groups/{id}` | groups (the group `Admin` is built in) |
| `GET/POST /api/persons` · `GET/PUT/DELETE /api/persons/{id}` | people with groups and devices |
| `POST /api/persons/{id}/devices` | issue a certificate directly (returns the `.p12`) |
| `GET /api/devices` · `POST /api/devices/{id}/revoke` · `GET /api/devices/revoked.csv` | devices, revoke, export |

## Invitations (phase 2)

1. Admin: `POST /api/persons/{id}/invites` → link `https://<controller>/e/<token>`, QR code
   (`GET /api/invites/{id}/qr.svg`) and a 6-digit **confirmation code** that is shared separately (e.g. by phone). Token and
   code are stored encrypted in the database; lookups use the SHA-256 of the token. Valid for 7 days (1–30).
2. Guest (public, no sign-in): `GET /api/enroll/{token}` shows the name, free slots and the reachable services;
   `POST /api/enroll/{token}/register` with device name, platform and code creates a request and returns a secret for the
   status query (`X-Enroll-Secret`). 5 wrong codes block the invitation; there is also throttling per IP.
3. Admin: `POST /api/enrollments/{id}/approve` or `/reject`.
4. Guest: `POST /api/enroll/{token}/requests/{id}/certificate` returns the `.p12` with a password – **exactly once**. The
   access lists are then applied again.

The page `/e/<token>` is reachable without a sign-in and without an admin certificate.

## Web interface only with an admin certificate

- On the controller domain, Caddy always asks for a client certificate (`verify_if_given`) and passes the fingerprint to the
  controller as `X-Tesseract-Client-Fingerprint` (a header sent by the client is overwritten).
- `GET /api/auth/device` recognises admin devices (active devices of non-blocked people in the built-in group `Admin`) – the
  sign-in page shows this.
- `PUT /api/settings/admin-access` turns on the protection, **but only** if the request itself comes with an admin
  certificate (protection against locking yourself out). Caddy then blocks everything except the public pages, and the
  controller additionally checks every signed-in request and the sign-in.
- Emergency exit: `tesseract admin mtls off`.

## Nodes with an agent (phase 4)

Procedure and agent side: [agent.md](agent.md).

| Method & path | Purpose |
|---|---|
| `POST /api/nodes` | create a node with an agent → join token + command (needs the CA) |
| `PUT /api/nodes/{id}` · `DELETE /api/nodes/{id}` | change name/location · delete (only without hosts, not `local`) |
| `POST /api/nodes/{id}/token` | new join token (e.g. agent set up again) |
| `POST /api/nodes/{id}/approve` · `/reject` | confirm a join request (signs the CSR) or reject it |
| `GET /api/nodes/{id}/drift` | differences running config ↔ controller (path, before, after, host) |
| `POST /api/nodes/{id}/overwrite` · `/accept` | overwrite or adopt drift |
| `/api/agent/*` | interface for the agent – see [agent.md](agent.md#interface) |

`GET /api/nodes` returns for each node `state` (`pending`, `online`, `offline`, `drift`, `error`), last contact, versions,
modules, join status and drift. A background task checks local nodes every 30 s (running config, modules every 10 min).

## Observability (phase 5)

| Method & path | Purpose |
|---|---|
| `GET /api/logs?q=&filter=&limit=&before_id=&after_id=&from=&to=` | logs, newest first; `after_id` for live; `from`/`to` (ISO) = only this time window |
| `GET /api/logs/{id}` · `POST /api/logs/{id}/exclude` | details (host, IP today) · rules as an exception at the host |
| `GET /api/stats/security\|traffic\|usage?range=24h\|7d\|30d&node=` | statistics |
| `GET /api/stats/host\|traffic\|security\|bots\|geo\|countries?from=…&to=…` | custom range (ISO, 5 minutes to 90 days) instead of `range`; previous period of equal length directly before; steps up to 2 h per minute, up to 8 h per 5 minutes, otherwise hourly (`step` in seconds in the response) |
| `GET /api/stats/person?person_id=&range=…` or `from`/`to` | statistics of a person (#53): history with previous period, hosts, devices (system/browser from the user agent), heatmap, denied, host sign-ins, locations |
| `GET /api/stats/me` | the same for your own person (signed in by device certificate, also role “Own services”) |
| `GET /api/stats/people?range=7d\|30d&group_id=&inactive_days=30` | overview of people: active per day/week, new people and devices, unused ones, certificates expiring soon, host sign-ins, ranking |
| `GET /api/audit?kind=admin\|system\|guest\|agent` · `/api/audit/verify` · `/api/audit/export.csv` | audit log, chain verification, CSV |
| `GET/PUT /api/settings/observability` · `POST …/token` · `GET …/grafana.json` | log retention, metrics, token, dashboard |
| `GET /metrics` | Prometheus (at the root, protection see settings) |
| `GET/PUT /api/settings/notify` · `POST /api/settings/notify/test` | notifications |
| `GET /api/integrations` · `POST /api/integrations/{kind}/test` | status of the integrations, check a connection |
| `GET /api/privacy` · `POST /api/privacy/preview` · `/apply` | privacy settings, see [datenschutz.md](datenschutz.md) |

Filter syntax of the logs: `host:git status:403 status:5xx ip:198.51.100.7 ip:198.51.100.0/24 reason:waf rule:942100
node:pi method:POST device:iphone person:anna country:DE` and free text. Filters: `all`, `denied`, `mtls`, `waf`, `ip`.

## Database & migrations

Changing the schema:

1. Adjust the models in `db/models.py`.
2. Create a new migration (Alembic autogenerate against an empty database) and store it under
   `db/migrations/versions/` with a consecutive number; replace generated types
   `tesseract.db.models.UTCDateTime()` with `sa.DateTime()`.
3. `uv run pytest` – the tests run against the migrated schema.

Timestamps are stored as UTC and always returned with a time zone.

## Configuration

All settings come from environment variables or a `.env` in the working directory.

| Variable | Default | Meaning |
|---|---|---|
| `TESSERACT_HOST` | `127.0.0.1` | bind address |
| `TESSERACT_FORWARDED_ALLOW_IPS` | private networks | from whom `X-Forwarded-For` is accepted (Caddy in front) |
| `TESSERACT_BACKUP_DIR` | `data/backups` | folder for local backups |
| `TESSERACT_PORT` | `8000` | port |
| `TESSERACT_RELOAD` | `false` | auto-reload (development only) |
| `TESSERACT_DATA_DIR` | `data` | persistent data (database, CA, backups) |
| `TESSERACT_DATABASE_URL` | SQLite in `DATA_DIR` | different database URL |
| `TESSERACT_STATIC_DIR` | – | built frontend; empty = API only |
| `TESSERACT_CADDY_ADMIN_URL` | `http://caddy:2019` | Caddy admin API of the local node |
| `TESSERACT_CADDY_TLS_ADDRESS` | host of the admin URL `:443` | Caddy's HTTPS port for the certificate overview |
| `TESSERACT_CADDY_ADMIN_LISTEN` | `0.0.0.0:2019` | admin address written to the generated Caddy config |
| `TESSERACT_CONTROLLER_DOMAIN` | – | domain of the Tesseract web interface (Compose: `TESSERACT_DOMAIN`) |
| `TESSERACT_CONTROLLER_UPSTREAM` | `tesseract:8000` | how Caddy reaches the controller |
| `TESSERACT_SYNC_ON_START` | `true` | apply the config to all nodes on start |
| `TESSERACT_SECRET_KEY` | – | master key (Base64, 32 bytes); empty = `secret.key` in the data directory |
| `TESSERACT_CADDY_WAF_LOG` | – | path in the Caddy container for WAF hits (auto-ban) |
| `TESSERACT_WAF_LOG_PATH` | – | path under which the controller reads the same file |
| `TESSERACT_CADDY_ACCESS_LOG` | – | path in the Caddy container for the access log (logs, statistics, metrics) |
| `TESSERACT_ACCESS_LOG_PATH` | – | path under which the controller reads the same file |
| `TESSERACT_GEOIP_DB` | – | optional GeoIP database (`.mmdb`, e.g. GeoLite2-Country, DB-IP Lite) |
| `TESSERACT_GEOIP_AUTO` | – | `dbip` = download the GeoIP database (DB-IP Lite) and renew it monthly without a restart; `dbip-city` with cities, `+asn` additionally network operators (e.g. `dbip-city+asn`). Makes an outgoing connection, therefore off by default |
| `TESSERACT_GEOIP_ASN_DB` | – | optional ASN database (`.mmdb`, e.g. GeoLite2-ASN) for the network operators |
| `TESSERACT_TIMEZONE` | – | time zone of the controller for the monitor's maintenance windows (e.g. `Europe/Berlin`); empty = `TZ`, otherwise UTC |
| `TESSERACT_BACKGROUND_TASKS` | `true` | background tasks (auto-ban, logs, checking local nodes, notifications) |
| `TESSERACT_ADMIN_USERNAME` | `admin` | name of the admin |
| `TESSERACT_AGENT_API_PUBLIC` | `true` | exclude the node interface (`/api/agent/…`, `/install/…`) from `TESSERACT_ADMIN_NETWORKS`; `false` = nodes only from these networks as well |
| `TESSERACT_ADMIN_NETWORKS` | `0.0.0.0/0,::/0` | networks (comma-separated, CIDR) the web interface can be reached from; otherwise Caddy drops the connection. Invitations, renewal, agent interface, `/metrics` and `/install` stay reachable everywhere |
| `TESSERACT_ADMIN_PASSWORD` | – | admin password (at least 12 characters), applies on every start; empty = random password in the log |
| `TESSERACT_ADMIN_PASSWORD_FILE` | – | password from a file (Docker secret), takes precedence |
| `TESSERACT_DOCKER_HOST` | – | Docker API of the local node for hosts from container labels (`tcp://docker-proxy:2375`, `unix:///var/run/docker.sock`) |
| `TESSERACT_LOGS_EXTERNAL` | – | `true` = log view and statistics from Loki/VictoriaLogs (applies on every start) |
| `TESSERACT_RESTIC_BIN` | `restic` | restic for the backup target “Restic” |
| `TESSERACT_CLOUDFLARE_TOKEN` | – | Cloudflare token for DNS-01 (hosts, wildcards and the web interface itself); applies on every start, locked in the web interface |
| `TESSERACT_CLOUDFLARE_TOKEN_FILE` | – | token from a file (Docker secret), takes precedence. On the very first start, the Caddy container only reads `TESSERACT_CLOUDFLARE_TOKEN` |
| `TESSERACT_ACME_EMAIL` | – | fix the Let's Encrypt email (overrides the web interface on start) |
| `TESSERACT_LOGS_DAYS` | – | fix the log retention |
| `TESSERACT_INTERNAL_NETWORKS` | – | fix the internal networks, comma-separated |
| `TESSERACT_TRUSTED_PROXIES` | – | fix the trusted proxies, comma-separated |
| `TESSERACT_COOKIE_SECURE` | `true` | session cookie only over HTTPS |
| `TESSERACT_SESSION_HOURS` | `12` | session duration without “stay signed in” |
| `TESSERACT_SESSION_REMEMBER_DAYS` | `30` | session duration with “stay signed in” |
| `TESSERACT_LOG_LEVEL` | `info` | log level |

## Quality

```bash
uv run pytest
uv run ruff check .
uv run ruff format .
```

Add dependencies: `uv add <package>` or `uv add --dev <package>`.
