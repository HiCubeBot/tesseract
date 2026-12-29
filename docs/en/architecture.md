# Architecture

[Deutsch](../architecture.md) · **English**

## Overview

```
                Internet
                   │
     ┌─────────────┼───────────────────────────────┐
     │  Node (e.g. edge-fra)                        │
     │  ┌──────────────────────────┐                │
     │  │ Caddy                    │  :80 / :443    │
     │  │  IP filter → mTLS → WAF  │                │
     │  │  (Coraza) → auth → proxy │──► services    │
     │  └────────▲─────────────────┘                │
     │           │ admin API (local only)           │
     │  ┌────────┴─────────┐                        │
     │  │ Tesseract agent  │                        │
     │  └────────┬─────────┘                        │
     └───────────┼──────────────────────────────────┘
                 │ outbound mTLS connection (also behind NAT)
     ┌───────────▼──────────────────────────────────┐
     │ Controller (this repository)                  │
     │  FastAPI  ── API /api/*                       │
     │  Svelte UI ── served under /                  │
     │  SQLite · CA (intermediate cert) · backups    │
     └───────────────────────────────────────────────┘
```

### Components

| Component | Technology | Task |
|---|---|---|
| **Controller** | Python 3.13, FastAPI, uv | single source of truth: hosts, people, devices, grants, CA, versions, audit. Generates the Caddy config for every node. |
| **Web UI** | Svelte 5, Vite, TypeScript | administration interface; served by the controller as a static build. |
| **Caddy** | Caddy 2 + `coraza-caddy` + DNS modules | reverse proxy, ACME, mTLS verification, WAF. |
| **Agent** | Python | runs on every further node, keeps the connection to the controller, loads the config via the local Caddy admin API, delivers status, logs and metrics. |

The Caddy in the same Compose network is the node `local`: the controller talks directly to its admin API
(`TESSERACT_CADDY_ADMIN_URL`). All further nodes have an agent that contacts the controller outbound and
fetches the config – see [Nodes with an agent](#nodes-with-an-agent-phase-4) and [agent.md](agent.md).

## Path of a request

1. **IP filter** – blocked IPs / allow-only lists (client IP from a trusted proxy if applicable)
2. **TLS + mTLS** – private hosts require a client certificate from the Tesseract CA
3. **Coraza WAF** – OWASP CRS, logging or blocking depending on the mode
4. **Bot protection** (optional, per host) – Anubis, see
   [deployment.md](deployment.md#bot-protection-with-anubis-optional)
5. **Authelia** (optional, per host) – Caddy `forward_auth` to an existing Authelia instance. Purely
   middleware for hosts: Tesseract only generates the Caddy directive; Authelia manages users and two-factor.
   The Tesseract web interface does **not** use this middleware and has its own sign-in, optionally via OIDC
   ([anmeldung.md](anmeldung.md)).
6. **Host sign-in** (optional, per host) – built-in sign-in by Tesseract (`forward_auth` to the controller),
   see [host-anmeldung.md](host-anmeldung.md).
7. **Reverse proxy** to the target

## Security model

- **Own PKI:** the root CA (ECDSA P-384) is kept offline and is only needed to sign new intermediate
  certificates. The device intermediate certificate is stored encrypted on the controller and signs device,
  admin and node certificates. You can import an existing CA (also RSA) and switch the root (from 1.4): Caddy
  trusts every valid intermediate certificate that still has active devices or nodes.
- **One device = one certificate.** Permissions belong to people/groups, not to devices; a lost device is
  revoked individually.
- **Admin UI protected twice:** admin device certificate (mTLS) + password/passkey/SSO. Password reset only
  locally via the CLI.
- **Public surfaces without a certificate:** the invitation page, setup link, renewal and host sign-in, all
  with rate limits – complete list in [security.md](security.md#attack-surface).
- **Invitation:** link + separately shared confirmation code + approval by the admin.
- **Nodes:** the agent connects outbound via mTLS (node certificate from the intermediate certificate, plus an
  agent token); Caddy's admin API is never public.
- **Audit log:** entries are linked by checksums and individual ones cannot be changed. With a time limit
  (Settings › Privacy), only the oldest are deleted.

## mTLS in Caddy (phase 2)

| Case | TLS policy (by SNI) | HTTP level |
|---|---|---|
| Whole host protected, “Reject connection” | `require_and_verify` + leaf verifier with all approved device certificates → revoked devices fail in the handshake | additional fingerprint check |
| Whole host protected, “Notice page” | `verify_if_given` | without an approved certificate 403 + notice page |
| Public host with protected paths | `verify_if_given` | only the paths require an approved certificate (403) |
| Protected host with public paths | `verify_if_given` | everything except the paths requires a certificate |

- The trust anchor is the device intermediate certificate (`trusted_ca_certs`); there is always an empty
  catch-all policy for all other hosts.
- The access list = active devices of non-blocked people who have been granted access directly or via a group.
  It is regenerated and applied for every new, revoked or expired device and every change to people/groups. A
  CRL is therefore not needed.
- Protected hosts are always redirected to HTTPS on port 80.
- Paths are compared by Caddy's `path` matcher (case-insensitive, normalised); `/admin` automatically covers
  `/admin/*`.
- The controller generates device keys when issuing and delivers them as a `.p12` with a password. With “Keep
  certificates” (default) both are stored encrypted so they can be retrieved again; otherwise only the
  certificate is stored.

## Coraza WAF (phase 3)

- Per host `off` / `detect` (log only) / `block`, paranoia level 1–4, rule exceptions (`SecRuleRemoveById`).
  New hosts take the defaults from Settings › Integrations (factory setting: log only, level 1).
- Generated directives: `coraza.conf-recommended` + OWASP CRS (built into the module),
  `SecResponseBodyAccess Off` (no buffering of responses), paranoia via `tx.blocking_paranoia_level`.
- Order within the host: certificate block → WAF → WebSocket block → compression → proxy.
- The module writes hits as `WAF rule violation detected` with `client_ip` and `hostname` to the Caddy log –
  the basis for the auto-ban.

## IP filter and proxies (phase 3)

- Per host `off` / `block` / `allow` with individual IPs/networks and named IP lists (resolved when
  generating). The filter is the first route in the host – before the certificate block and WAF. An empty
  “Allow only” list is rejected.
- Caddy matcher `client_ip`: only considers `X-Forwarded-For` from **trusted proxies** (`trusted_proxies` on the
  server, e.g. the “Cloudflare” list from the template).
- If a list changes, all nodes are applied again; lists in use cannot be deleted.
- Since 1.35 the lists are called “Networks” (table `ip_lists`, description = note). “Internal networks” builds
  on them: individual ranges plus selected networks. Networks for a single host are stored at the host
  (`hosts.networks`).

## Security by network (1.35)

- Optional rules per host in a fixed order (`host_net_rules`): networks → access (public / certificate with its
  own grants / blocked), WAF mode and paranoia level, host sign-in, Authelia; `null` = like host.
- Caddy: a subroute within the host with one route per rule (`client_ip` matcher, i.e. the forwarded IP behind
  trusted proxies), containing the host's complete chain with the rule's deviations; the last route without a
  matcher is “Everyone else”. “Internal only” and robots.txt run before it, and areas still apply within every
  rule.
- mTLS: during the handshake, Caddy decides by SNI, not by IP. If a network has no certificate requirement, the
  TLS policy becomes `verify_if_given` and the check happens per request (403). The strict handshake abort only
  exists if no network is public. If only one network requires a certificate, Caddy also asks for it on the
  public host.
- Log: `log_append` with `tesseract_net` = name of the rule (its networks), `*` = everyone else; shown as
  “Network rule” in the log view, search `net:Home`.

## Authelia as host middleware (phase 3)

- Settings › Integrations: address of the Authelia instance (as seen from the node) and the headers passed to the
  service (default `Remote-User`, `-Groups`, `-Email`, `-Name`).
- Per host “Login via Authelia” → Caddy `forward_auth` to `/api/authz/forward-auth` (Authelia ≥ 4.38). On 2xx
  the headers are taken over – they are always deleted first so that a client cannot forge them; otherwise
  Authelia's response (sign-in redirect) goes to the browser. If Authelia is unreachable, the host stays closed
  (502); without an address 503.
- Order: IP filter → certificate → WAF → bot protection → Authelia → service.
- The Tesseract web interface does not use Authelia as middleware. Authelia can be the OIDC provider for admins
  ([anmeldung.md](anmeldung.md#sso-via-openid-connect)).

## Host sign-in by Tesseract (1.32)

- Built-in alternative to Authelia: Caddy `forward_auth` to the controller (`/api/hostauth/<id>/verify`), locally
  directly to `TESSERACT_CONTROLLER_UPSTREAM`, on agent nodes via `https://<TESSERACT_DOMAIN>` (with matching
  host header and SNI).
- Central sign-in page under the controller domain (`/h/<id>`), back to the host with a one-time code that Caddy
  passes to the controller under `/.tesseract/auth/callback`. The cookie therefore always belongs to the host
  domain.
- Order: … → bot protection → Authelia → host sign-in → service. Details:
  [host-anmeldung.md](host-anmeldung.md).

## Certificates via DNS-01 (phase 3)

- Challenge per host `http` (HTTP-01, port 80) or `dns` (DNS-01 via Cloudflare). Wildcard hosts
  (`*.example.com`) only work with DNS-01 and are routed **after** the specific names.
- The Cloudflare API token (permissions “Zone · Zone · Read” and “Zone · DNS · Edit”) is stored
  AES-GCM-encrypted in the settings, never returned, only noted as “changed” in the audit log and redacted in
  `GET /api/nodes/{id}/config`. It has to be in plain text in the config applied to Caddy.
- One separate ACME policy per challenge type; the Let's Encrypt email applies to both.

## Host areas (phase 3)

- An area = paths (e.g. `/api`, `/admin`) with different rules; every setting is either “like host” (`null`) or
  overridden: access (public / certificate with its own grants), WAF mode + additional exceptions, Authelia
  on/off, host sign-in, IP filter.
- Caddy: one route per area with a `path` matcher and a complete chain of its own (IP → certificate → WAF →
  Authelia → service) before the host's chain; the first matching area wins (order in the UI).
- Areas with “public” make a protected host soft (`verify_if_given`); areas with a certificate make even a public
  host ask for certificates. For the handshake, all devices count that are allowed anywhere on the host.
- The simple path exceptions from phase 2 remain for everyday use; areas are the detailed variant.

## Auto-ban (phase 3)

- Caddy writes WAF hits (logger `http.handlers.waf`, level ERROR) as JSON to a separate file
  (`TESSERACT_CADDY_WAF_LOG`, in the Compose stack `/var/log/tesseract/waf.log`, mode 0644, rotation at 10 MB).
  The controller keeps reading the same file through a shared volume (`TESSERACT_WAF_LOG_PATH`) every 5 seconds.
- Hits per IP are counted within the time window; from the threshold (default 20 in 10 min) the IP is banned for
  the configured duration (default 24 h) – unless it is in the exceptions (default: localhost). Bans expire
  automatically.
- Banned IPs are in a single `client_ip` route **after** the controller route and before all hosts – so the admin
  does not lock themselves out of the web interface.
- Ban/unban by hand: `POST /api/bans`, `DELETE /api/bans/{id}`. `hours: null` bans permanently (`expires_at`
  empty) – such bans never expire and are only lifted by unblocking.
- The agents deliver the hits of the other nodes (`POST /api/agent/logs`, buffered).

## Internal services (phase 3b)

- Switch **“Internal networks only”** per host (can be combined with “Certificate only”). The internal networks
  (LAN, VPN) are defined centrally under Settings › Integrations.
- First route in the host: `not remote_ip <internal networks>` → `static_response` with `abort` – strangers get no
  answer, not even on port 80. `remote_ip` is the real connection IP; `X-Forwarded-For` deliberately does not count
  here.
- Certificate: public names only with DNS-01 (the host is not reachable from outside); internal names (`.lan`,
  `.home.arpa`, `.home`, `.internal` …) get one from Caddy's own CA – its root must then be trusted on the devices.
- Network requirements: split DNS – the internal DNS server points to the proxy's LAN IP; with NAT loopback via the
  router, the router's IP may otherwise arrive as the sender; with Docker port publishing, check that Caddy sees
  the real client IP.

## Shared wildcard certificates (phase 3b)

- For wildcards entered under Settings › Integrations (e.g. `*.home.example.com`), Caddy obtains certificates via
  DNS-01 (`tls.certificates.automate` + a separate ACME policy) – even without a host of their own.
- Hosts exactly one level below are in `automatic_https.skip_certificates` and get no individual certificate; Caddy
  serves the wildcard certificate for their name (verified with a real Caddy). Their names therefore do not appear
  in the CT logs.
- Only with a stored Cloudflare token; internal hosts with a public name are thus possible even without their own
  DNS-01.

## Certificate overview (phase 3b)

- Caddy's admin API does not list managed certificates. The controller therefore opens a TLS connection to Caddy for
  each host (plus the controller domain and one example name per wildcard) (`TESSERACT_CADDY_TLS_ADDRESS`, otherwise
  host of the admin URL with port 443) and reads the served certificate – even with strict mTLS (TLS 1.3 delivers the
  server certificate before the client check) and with internal hosts (the abort comes only afterwards).
- Grouped by fingerprint: names, issuer (Let's Encrypt, ZeroSSL, Caddy CA …), validity, challenge type, hosts using
  it. Status “expires soon” below 21 days (Caddy renews ~30 days before); Caddy's local CA is short-lived on purpose
  and does not count.
- The result is cached for 5 minutes; “Check again” forces a new read.
- `GET /api/certificates[?refresh=true]`

## Custom certificates (phase 3b)

- Upload a certificate (PEM, with chain) and an unencrypted key; it is checked that the key matches the certificate.
  The key is stored AES-GCM-encrypted in the database and never returned; it is redacted in the config display.
- Selectable per host. Caddy gets the certificate via `tls.certificates.load_pem` with the tag
  `tesseract-custom-<id>`, a TLS policy by SNI with `certificate_selection.any_tag`, and the host is in
  `skip_certificates` (no automatic certificate).
- “Renew” replaces certificate and key and applies immediately; certificates in use cannot be deleted.

## Nodes with an agent (phase 4)

- `nodes.kind`: `local` (the controller loads via the admin API) or `agent`. For agent nodes, “Apply” only records the
  desired state (`desired_hash`); the agent fetches it via long polling (`GET /api/agent/config`, up to 25 s). This
  needs no inbound connection to the node and no WebSockets through proxies.
- Joining: token (SHA-256 in the database, 30 min, single use) → the agent's CSR → confirmation by the admin →
  certificate `node:<name>` (EKU clientAuth, 2 years) + agent token, both can be fetched once. Node certificates are on
  no access list.
- Authentication: Caddy verifies the client certificate on the controller domain (`verify_if_given`, intermediate
  certificate) and passes on the fingerprint; the controller compares it **and** the agent token. `/api/agent/*` is one
  of the paths that stay reachable without an admin certificate even if the web interface is protected.
- The config for agent nodes has no route for the controller domain; the agent reports the admin address
  (`admin_listen`).
- Drift: `applied_hash` (loaded) vs. `running_hash` (running in Caddy, `GET /config/` – verified with a real Caddy: same
  checksum as the loaded config). In case of drift, the running config is stored and shown as a path diff (with host).
  Overwrite = `force_seq + 1`, adopt = `accepted_hash`. The controller checks the local node every 30 s.
- Modules: probe Caddyfiles via `POST /adapt` – the adapter fails if a module is missing.
- WAF hits of the agents go into the same auto-ban (`app.state.autoban`) as those of the local Caddy; bans go to all
  nodes.

## Observability (phase 5)

- **Access log:** Caddy writes `tesseract_access` as JSON on every node (without the controller domain, `skip_hosts`).
  Every blocking route enters its reason via `log_append` (`tesseract_reason`: `ip`, `ban`, `mtls`, `internal`,
  `websocket`, `authelia` …). For this, the generated config contains a marker that `build_config` resolves – without an
  access log, the config stays unchanged.
- **WAF matching:** Coraza writes one line per rule with `[id …] [msg …] [unique_id …]` and, when blocking, “WAF rule
  violation detected”. Grouped by `unique_id` and matched to the access entry by client IP + URI (± 5 s); pending hits
  are kept for 60 s.
- **Collecting:** local node via a shared volume (`TESSERACT_ACCESS_LOG_PATH`), other nodes via `POST /api/agent/logs`
  (the agent buffers on disk, at most 200,000 lines). Stored in `log_entries` (SQLite), deleted after `logs_days`.
  Devices via the serial number of the client certificate, countries from an optional `.mmdb`.
- **Statistics** calculate directly on `log_entries`; time series as UTC hours, combined into local time by the frontend.
  Daily values are kept permanently.
- **Audit chain:** `hash = SHA-256(previous hash + content)`, sealed afterwards in ID order (background, retrieval,
  start). SQLite triggers forbid changing/deleting sealed entries; only the retention limit and erasing a person lift them
  within a transaction. Note: a migration that recreates `audit_log` in batch mode must create the triggers again.
- **Metrics:** counters in memory while reading the logs (reset on restart – normal for Prometheus), state from the
  database, Caddy metrics with the label `node` (local on retrieval, agents with the status). `/metrics` is at the root and
  allowed on the controller domain; the controller checks the protection (token, admin certificate, IP via
  `X-Forwarded-For` from Caddy).
- **Notifications:** the source is the audit log (cursor in the settings). Online/offline changes of the nodes are recorded
  as `node_offline`/`node_online` for this.

## Tasks for agents (1.1)

- The controller puts tasks into a queue in memory (`TaskBroker`); the agent picks them up in the next round of its long
  polling (after 1 s at the latest) and reports the result. No inbound connection to the node, time limit per task.
- Only for agents from 1.1 (reported version); older ones get no tasks, and the check then runs from the controller with a
  note, as before.
- Tasks: `tcp` (target reachable?), `certs` (served certificates via TLS with SNI), preview images and `service`
  (integration reachable from the node?).

## Decisions

| Topic | Decision | Note |
|---|---|---|
| Database / ORM | SQLite + SQLAlchemy 2 + Alembic | SQLite is enough for the controller and easy to back up. |
| Log store | SQLite with retention (default 14 days), optionally also Loki or VictoriaLogs | The web interface reads SQLite or, if you choose, the external store. |
| Admin sign-in | password, passkey or SSO, plus an admin device certificate | see [anmeldung.md](anmeldung.md) |
