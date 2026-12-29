# Feature list

[Deutsch](../features.md) · **English**

The **Version** column shows since when a feature exists. Single digits (1–6, 3b) are the phases before version 1.0, see the
[roadmap](../roadmap.md) (German).

## 1. Proxy hosts (NPM replacement)

| Feature | Description | Version |
|---|---|---|
| Host list | Search by domain/target, filters (all / active / mTLS / disabled / drafts) and node; turn hosts on and off with a switch in the row (they stay saved but are not sent to Caddy) | 1 / 1.5 |
| Hosts from Docker labels | Containers with `tesseract.domain` become hosts (port, target, access, internal networks, grants, WAF, challenge type by label). Locally via a socket proxy; agent nodes report their containers. New hosts as drafts, label changes apply, stopped/removed containers disable the host; marked in the list and on the host page | 1.6 |
| Uptime monitor | Every minute: node connected? Host's target reachable (from the node)? Outage from the second failure, incidents, notification “Service unreachable”; can be turned off per host | 1.17 |
| Maintenance windows in the monitor | Recurring (weekdays, also past midnight) and one-off time windows per host with a note and grace period: the monitor keeps checking but reports nothing, and outages count as maintenance instead of against availability; if the service is still down afterwards, it is reported as usual. Local time of the controller (`TESSERACT_TIMEZONE`), also when the clocks change. Shown in the host list, Operations and the status page | 1.40 |
| Public status page | Can be turned on under Settings › General (default: off); `/status` without signing in: selected services with their own name, state and availability of the last 90 days – without domains and addresses | 1.17 |
| Maintenance mode | Per host or for several selected hosts: immediately or scheduled (start/end), the whole host or only certain paths. Visitors get `503` with `Retry-After` and a freely designed maintenance page (Markdown or custom HTML, embedded logo and files, countdown, German/English, preview). Exceptions: admin devices, the host's approved devices (mTLS), internal networks, IP lists, paths. Templates under Settings › Maintenance pages. The uptime monitor reports no outage during maintenance, and the status page shows “Maintenance” | 1.39 |
| Edit host | Separate page with tabs General · Access · Security · Statistics · History; active switch in the header, preliminary checks as when creating, warning about unsaved changes | 1.5 |
| Host wizard | 3 steps: domain & target → access → check & apply | 1 |
| Target | Scheme (http/https), target IP/host and port, choice of node; for https optionally without verifying the certificate (self-signed) | 1 / 4 / 1.1 |
| Options | HTTP→HTTPS redirect, WebSockets, compression (gzip/zstd) | 1 |
| Automatic DNS record | Selectable when creating: Tesseract creates the record at Cloudflare and changes/deletes it with the host. One default per domain – CNAME to a name (e.g. DDNS) or A/AAAA to the node's public IPs or your own, optionally via the Cloudflare proxy; can be changed per host. Other records are left alone | 1.9 |
| Automatic preliminary checks | DNS points to the selected node (public IPs per node under Nodes › Edit), target reachable (for agent nodes checked from the node), domain free | 1 / 1.1 / 1.4.1 |
| TLS via Let's Encrypt | HTTP-01; DNS-01 (Cloudflare) for wildcards/hosts without port 80 | 1 / 3 |
| Web interface via DNS-01 | With `TESSERACT_CLOUDFLARE_TOKEN` in `.env`, the web interface also gets its certificate via DNS – without port forwarding, also for names that only exist in the home network | 1.4.2 |
| Shared wildcard certificates | Obtain a wildcard certificate (e.g. `*.home.example.com`) once via DNS-01 and use it for all matching hosts, which still have their own settings. Does not reveal individual host names in the public certificate transparency logs | 3b |
| Certificate overview | All certificates in one place (like NPM): name(s), issuer (Let's Encrypt, ZeroSSL, local, custom), valid from/to, challenge type (HTTP-01/DNS-01), which hosts use it, status (valid, expires soon, renewal error), node; “Certificates expiring soon” in the overview | 3b |
| Custom certificates | Upload certificate + key (e.g. from a company CA) and assign them to hosts; key stored encrypted | 3b |
| Draft / export | Save a host as a draft, view the configuration as JSON | 1 |
| Versioning | Every saved change becomes a version; before/after diff including the Caddy config excerpt | 1 |
| Reset | Restoring an old version = a new version that is applied | 1 |

## 2. Access via mTLS (VPN alternative)

| Feature | Description | Version |
|---|---|---|
| Access type per host | **Public** (Let's Encrypt only) or **approved devices only (mTLS)** | 2 |
| Access type “Internal” | Only from internal networks (LAN, VPN), defined centrally in the settings; the real connection IP is checked, not `X-Forwarded-For`. Strangers see nothing – the connection is dropped without an answer. Certificate by default via DNS-01/wildcard (no public DNS record needed). Optionally also “admin devices only” via mTLS | 3b |
| Internal without certificate | Selectable per host with “Certificate only”: requests from the internal networks get through without a client certificate, while the requirement still applies from outside (e.g. for TVs, printers, apps without mTLS). The real connection IP is checked; without a certificate the answer is then “403” instead of a handshake abort | 1.12 |
| Tesseract itself may access | Per host with a certificate requirement: the controller gets through with its own client certificate (e.g. notifications to ntfy behind Tesseract) – regardless of IP and Docker network; the certificate renews itself | 1.21 |
| Behaviour without a certificate | Reject the connection (TLS handshake fails) **or** show the “No access” notice page (with service, own IP, time and request ID for questions) | 2 |
| Grants | To groups and people; automatically apply to all of the person's devices | 2 |
| Access matrix | Group/person × service, distinguishes “allowed directly” and “via group”; apply or discard changes together | 2 |
| Automatic update | New device of a person → access lists are extended and applied again | 2 |
| Access per path | Make individual paths of a host public or protect them via mTLS, e.g. `/api/*` open from the internet, `/admin/*` only for approved devices. Two modes: host public with protected paths, or host protected with public paths. Separate grants per path are possible (e.g. `/admin/*` only for the Admin group). Without a certificate the answer there is `403` or the notice page – a rejected TLS handshake per path is technically impossible | 2 |

## 3. People, groups & devices

| Feature | Description | Version |
|---|---|---|
| People | Create, edit, block; group membership; maximum number of devices | 2 |
| Groups | e.g. family, friends, guests, admin | 2 |
| Devices | One device = one client certificate, belongs to exactly one person | 2 |
| Device list | Search by device/person/fingerprint; status (active, expires soon, revoked); last seen | 2 |
| Retrieve a certificate again | `.p12` and password kept encrypted (can be turned off): download again at any time under Devices, show the password, delete the copy; to the phone by QR code (link 15 min, 3 downloads, without password) | 1.22 |
| Revoke / unrevoke / renew a device | Revoke an individual certificate and allow it again if needed (1.25.1); renew without a new registration (new .p12, grants stay), reminder 30/7 days before | 2 / 6 |
| Guests renew themselves | Open the link `https://<controller>/v` on the device – the still valid certificate is the proof, without invitation and approval. From an adjustable number of days before expiry (default 30), immediately after a CA switch; can be turned off (Settings › Certificate authority) | 1.2 |
| Validity | Limited (e.g. 1 year) or “unlimited” (limited by the intermediate certificate) | 2 |
| Export of revoked certificates | List of revoked certificates | 2 |
| LDAP sync | Take over people and groups from an LDAP directory and sync them regularly (name, email, groups), grants to LDAP groups; disabled or removed in LDAP → blocked including devices; preview, templates for OpenLDAP, AD, FreeIPA. Devices and certificates stay in Tesseract | 1.3 |
| Locations and unusual location changes | Per person a map, places (place, network operator, devices), history by device × IP × hour – from the access logs (devices) and the host sign-in (people without a certificate), for SQLite, Loki and VictoriaLogs. Warning about impossible travel (> 900 km/h, tolerance for mobile networks/VPN), simultaneous use, new country, new network operator and access from data centers; reaction per rule: show only, notify or suspend the device (the certificate stays valid, Caddy blocks until release). “Known” for X days, audit log, can be turned off, retention like the logs ([standorte.md](standorte.md)) | 1.42 |

## 4. Invitations

| Feature | Description | Version |
|---|---|---|
| Invite a person (admin) | Create person + group + number of devices, generate invitation link and QR code | 2 |
| Confirmation code | To be shared separately (in person/by phone) – an intercepted link alone is not enough | 2 |
| Approval by the admin | Accept or reject a registration request (device, OS, code correct); revoke an invitation | 2 |
| Guest: register device | Device detection, the key is generated only for this device | 2 |
| Guest: install certificate | Guide per platform (iOS, Android, macOS, Windows, Linux), connection test | 2 |
| Mobile views | Separate phone layouts for registration and installation | 2 |
| Several devices | The same link for further devices as long as slots are free | 2 |
| Public invitation page | Reachable without a certificate and without signing in | 2 |

## 5. Security per host

| Feature | Description | Version |
|---|---|---|
| Coraza WAF | Off / log only / block; OWASP Core Rule Set; paranoia level | 3 |
| Rule exceptions | Per host for false positives, can be created directly from a log entry | 3 |
| WAF rules | Catalogue of all OWASP CRS rules (matching the version in the Caddy image, generated during the build) with category, paranoia level, severity and hits (24 h / 7 / 30 days); per rule hosts, paths, affected fields; rule IDs linked everywhere | 1.28 |
| Central and targeted exceptions | Overview of all exceptions with comment, author and expiry date; exception only for one field (argument, header, cookie) and/or path instead of the whole rule; suggested from the log | 1.28 |
| Host areas | Paths with different rules (e.g. `/api/*`, `/.well-known/*`): access with separate grants, WAF, IP filter, Authelia – builds on “Access per path” (2.) | 3 |
| IP filter | Mode block / allow only; IP, CIDR or named network | 3 |
| Networks | Named networks with an optional note (e.g. “Home network” `192.168.178.0/24`, “IoT” – VLAN 20, switch in the basement), one network with several ranges; centrally under Settings › Integrations and additionally per host. Used for IP filters, trusted proxies, internal networks and “Security by network” ([#39](https://github.com/HiCubeBot/tesseract/issues/39)) | 1.35 |
| Security by network (advanced) | Host › Security, off by default: rules in a fixed order network → settings (access public / certificate only / blocked, grants, WAF mode and paranoia level, host sign-in, Authelia) plus “Everyone else” = the host's settings. The first matching rule applies (client IP, behind trusted proxies the forwarded one), and areas still apply in every rule; a network without a certificate requirement → check per request instead of a handshake abort. Applied rule in the access log (search `net:`) ([#39](https://github.com/HiCubeBot/tesseract/issues/39)) | 1.35 |
| Auto-ban | e.g. ban an IP for 24 h after 20 WAF hits in 10 min | 3 |
| Ban an IP by hand | Ban an IP or network for 1 hour to 1 year or permanently (until unblocked); applies on all nodes | 3 / 1.3.1 |
| Bot protection (Anubis) | Proof of work in front of the service per host against AI crawlers and scrapers, optionally only for certain paths; exempt paths for apps/APIs, devices with a certificate, internal networks and wanted bots without a check; one Anubis per node (Compose profile `anubis`); reason “Bot protection” in logs; separate statistics tab (challenged, rejected, passed, never passed, history, hosts, countries, clients, addresses – 1.30); Docker label `tesseract.bot` ([deployment.md](deployment.md#bot-protection-with-anubis-optional)) | 1.29 |
| Authelia as host middleware | Optional per host: before the service, Caddy asks an existing Authelia instance via `forward_auth`. Users, rules and two-factor are maintained in Authelia itself; Tesseract only sets up the forwarding. Protects only hosts, not the Tesseract web interface (see SSO for admins under 10.) | 3 |
| Host sign-in with passkey / hardware token | WebAuthn keys belong to the person (several, e.g. main and spare token), setup by setup link, removal by the person or admin. Per host as a second factor after the password or passwordless, “TOTP or passkey”, option for hardware tokens only (device-bound keys). Same WebAuthn basis and RP ID (controller domain) as the admin passkeys – works for hosts under all domains ([#42](https://github.com/HiCubeBot/tesseract/issues/42)) | 1.34 |
| Host sign-in with TOTP | TOTP belongs to the person and works for all hosts: setup by setup link with QR code (Users › person), 10 recovery codes, reset by the admin. Per host password, password + TOTP or only TOTP; people with access can sign in. Secret encrypted, protection against reusing a code, throttling per person, remember device for 30 days, person passed to the service as `Remote-User` ([#41](https://github.com/HiCubeBot/tesseract/issues/41)) | 1.33 |
| Host sign-in by Tesseract | Protect a host with a shared password – without Authelia: Caddy asks the controller via `forward_auth`, sign-in page under the controller domain (`/h/<id>`), cookie only for the host domain, duration 1 hour to 30 days, sign-out. Throttling per IP and host, failed attempts count towards the auto-ban, audit log; can be turned off per area (e.g. `/api`). Protection against CSRF and open redirects ([host-anmeldung.md](host-anmeldung.md), [#40](https://github.com/HiCubeBot/tesseract/issues/40)) | 1.32 |
| robots.txt | Caddy answers `/robots.txt` itself, before certificate and WAF: off (the service answers), allow all, deny all, deny AI crawlers (list maintained in the settings), block only certain paths or custom text with syntax check and preview; optional `Sitemap:`; use the service's robots.txt as a starting point. Default for new hosts and “deny all for mTLS hosts” in the settings; Docker label `tesseract.robots` | 1.23 |
| “Path of a request” visualisation | Shows the order IP filter → mTLS → WAF → bot protection → Authelia → host sign-in → service | 3 / 1.32 |

## 6. Nodes

| Feature | Description | Version |
|---|---|---|
| Node overview | Compact cards: location, Caddy version, hosts (public ones among them), last contact, configuration state, status (online, offline, changed locally, error), connection to the controller (address as seen by the agent, internal/private/internet); details with modules, agent version, certificate, IPs | 4 / 1.14 |
| Add node | Join token (30 min, single use) and installation command (`curl … /install/node.sh \| sudo sh`) – sets up Caddy and the agent on the server → compare the key fingerprint and confirm in the controller | 4 / 1.1 |
| Agent | Generates its own keys and opens an mTLS connection to the controller (long polling over HTTPS); no open admin port, works behind NAT | 4 |
| Config drift | Detects local changes (diff per host) – “Overwrite with controller” or “Adopt change” (until the next apply) | 4 |
| Module overview | Which Caddy modules (Coraza, DNS Cloudflare) each node has; hosts that need a missing module are rejected when saving | 4 / 1.1 |
| Offline buffering | Without the controller, Caddy keeps running with the last state; the agent buffers access and WAF logs and delivers them later | 4 / 5 |
| Update nodes | Update notice per node if the agent is older than the controller; with the optional updater (Compose profile `updater`, `node.sh --updater`) update one or all from the controller – one after another, with rollback if the new agent does not report back; otherwise the command for updating by hand. Audit log, notifications, reminder after 3 days ([#30](https://github.com/HiCubeBot/tesseract/issues/30)) | 1.38 |
| Restart without the controller | If Caddy restarts on a node, it loads the last known state (`--resume`); if that is missing, the agent loads it from its own copy (`last-config.json`) – without the controller | 1.4 |

## 7. Statistics & logs

| Feature | Description | Version |
|---|---|---|
| Security | Key figures with history and previous period (requests, denied, without certificate, Coraza blocked/only detected, IP filter, failed sign-ins), top IPs marked as own/internal and with bans, denied requests per hour, Coraza attack types, origin map of all requests with filter all / denied / accepted (circle area = count, local GeoIP database, map data from Natural Earth in the build) | 5 / 1.11 |
| Traffic & performance | Requests, visitors, data (out/in), response times (median/p95), 5xx errors, compression – with previous period; breakdown (status codes, HTTP version, browsers/apps/bots), paths with errors, clients with names, comparison of hosts; whole period from permanently kept daily values | 5 / 1.16 |
| Operations | Totals since the beginning, availability of nodes and hosts (30 days, daily bars), certificates (renewals, next expiries), records, latest outages | 1.17 |
| Map | Zoomable world map (cities with a city database), points grouped by zoom level; rankings of countries / cities / network operators (ASN); filter all / denied / accepted; clickable countries (zoom in, requests, denied, most frequent targets, cities and network operators of the country, link to the logs) | 1.16 / 1.19 |
| Map reworked | More precise borders from zoom 3 (Natural Earth 50m, small countries such as Luxembourg, Malta, Singapore clickable); countries coloured logarithmically with a legend (points / countries / both); with “All”, a red ring for the share of denied requests; filter by host, link from Host › Statistics; click a city or network operator → most frequent addresses with a link to the logs and “Block” (IP or /24 or /64, 24 hours); log search `city:` and `asn:`; full screen, keyboard (arrows, +/−, 0, Esc), table as an accessible alternative, better contrast in dark mode ([#50](https://github.com/HiCubeBot/tesseract/issues/50)) | 1.37 |
| Usage | Who uses what (person × service), device activity, heatmap weekday × time | 5 |
| People in usage | Under Statistics › Usage also: active people per day and week (device or host sign-in), new people and devices, people and devices without use for 14/30/90 days (candidates for cleaning up), certificates expiring in 30 days with last use, host sign-ins (success, failures, factor), ranking by requests or data; filter by group ([#53](https://github.com/HiCubeBot/tesseract/issues/53)) | 1.43 |
| Senders of the requests | Statistics › Senders and per host: classification by type (AI, search engine, SEO, scanner …), service and company from user agent, network operator and IP lists; fake identities (e.g. a false Googlebot) and addresses on block lists are marked. Lists can be turned on individually, default off | 1.46 |
| Statistics per person | Users › person › Statistics: requests and data with previous period (selectable range), used services with share and last use, comparison of devices (system and browser/app from the user agent), heatmap weekday × time, denied by reason, host sign-ins with failures and factors, locations. The same view for your own person under “My access”. Log search `person:` | 1.43 |
| Select a period by dragging | Drag a range with the mouse in the history charts (Host › Statistics, traffic, security, bot protection) (touch: long press and drag, or two fingers). Applies to the whole page, chip with ✕, back and zoom out, period in the URL (`?from=…&to=…`). Short ranges in steps of 1 or 5 minutes. Click on a bar/point → logs of exactly this window. Works with SQLite, Loki and VictoriaLogs | 1.41 |
| Statistics per host | “Statistics” tab per host: requests, visitors without bots, data (out/in), response time, 5xx, compression – compared with the previous period and with a trend line; history with previous period, denied by reason, origin, paths with errors, denied IPs with “Block”. In the host list: requests of the last 24 h with a trend line | 1.15 |
| Logs | Live view, search with filter syntax (`host:git status:403 ip:…`), detail view with rule and message, anomaly score (if Coraza writes it), reason for every rejection | 5 |
| Actions from logs | Ban an IP (24 h, all nodes), create an exception for a false positive, all entries of an IP | 5 |
| Filters | Period (24 h / 7 / 30 days), node | 5 |
| Loki | Additional log store: every entry also goes to Loki (push API, labels `node`, `host`, `reason`, the rest as JSON), buffered if Loki is unreachable. Loki optional in the Compose stack (profile `loki`), analysis in Grafana with LogQL | 1.2 |
| Logs and statistics from Loki/VictoriaLogs | If you want, the log view (search, live, details, exception from the log) and statistics query the external store instead of SQLite – as far back as it keeps data. Same filter syntax, translated to LogQL or LogsQL; key figures as aggregate queries | 1.6 |
| VictoriaLogs | Instead of Loki: the same entries via `/insert/jsonline` (stream fields `job`, `node`, `host`, `reason`, all other values as fields), tenant `AccountID[:ProjectID]`; optional in the Compose stack (profile `victorialogs`), queries with LogsQL | 1.4 |

## 8. Audit log

| Feature | Description | Version |
|---|---|---|
| Record | Every change and every sign-in – who, when, what, from which device/IP | 1 (basic) / 5 |
| Tamper-evident | Individual entries cannot be edited or deleted, checksum linked to the previous entry; with a time limit, only the oldest disappear | 5 |
| Filter & export | Search, filter by actor (admins, system, guests, agents), CSV export, verification of the chain | 5 |

## 9. Settings

| Feature | Description | Version |
|---|---|---|
| General | Controller domain, Let's Encrypt account, defaults for all nodes | 1 |
| Certificate authority | Root CA offline (e.g. USB stick), device intermediate certificate encrypted on the controller, ECDSA P-384, download the root certificate | 2 |
| CA switch | New intermediate certificate with the root key kept offline; the old one stays trusted until its devices are renewed; warning if devices are valid longer than the intermediate certificate; reminder 90/30/7 days before | 6 |
| Import a CA | Adopt an existing PKI: root certificate with root key (Tesseract creates the intermediate certificate) or with a finished intermediate certificate and key; ECDSA or RSA from 2048 bits; checks of CA attributes, issuer, key and validity | 1.4 |
| Root switch | Create or import a new root; the old intermediate certificate stays trusted as long as devices or nodes depend on it; agents then renew their node certificate by themselves | 1.4 |
| Privacy | Checklist with automatically checked and manually confirmed items; recommended settings with preview and confirmation; time limits for logs, log files and audit log (the checksum chain can still be verified), shortened IP addresses, masked parameters, counting visitors without their address; data export and erasure per person ([datenschutz.md](datenschutz.md), [#72](https://github.com/HiCubeBot/tesseract/issues/72)) | 1.50 |
| Status of the integrations | Gotenberg, Anubis, Authelia, log store and Cloudflare show whether they are reachable, with reason and next step; checked when saving, when opening and on demand, even before saving. Gotenberg, Anubis and Authelia are checked per node ([#73](https://github.com/HiCubeBot/tesseract/issues/73)) | 1.49 |
| Integrations | Authelia instance for the host middleware (URL, forwarded headers), networks, trusted proxies (X-Forwarded-For), Coraza defaults, Caddy modules per node | 3 |
| Notifications | Email, webhook, ntfy (token or user/password, clear error message for missing permissions; with the controller's own certificate also to targets behind mTLS hosts); event × channel × level (including node offline, service unreachable); bundling (at most once per 15 min), quiet hours at night | 5 |
| Metrics | Prometheus endpoint for the controller and all nodes, protected by bearer token / mTLS / IP list, `prometheus.yml` snippet, Grafana dashboard (JSON) | 5 |
| Grafana dashboards | Dashboards for Prometheus, Loki and VictoriaLogs in the repository (`docker/grafana/`), variables for data source, node and host, Sankey “origin → host → result”, certificate expiry, versions of the nodes; optional Grafana in the Compose stack (profile `grafana`) with provisioning; the download uses the same files ([#49](https://github.com/HiCubeBot/tesseract/issues/49)) | 1.36 |
| Git mirror | Hosts, Caddy config per node, IP lists and settings in readable form in a Git repository (HTTPS token or SSH deploy key); every change is a commit with the audit log entries as the message. Without keys, tokens, people and IP bans | 1.2 |
| Backup | Schedule (hourly/daily/weekly), targets local, S3-compatible and Restic repository (1.6), encrypted with a passphrase (AES-256-GCM, scrypt); root key never included; restore test; restore from a target or file, also on the command line | 6 |
| Migrate `.env` | `tesseract env migrate` brings `.env` up to date with `.env.example` after an update (also in the image): your values are kept exactly, unknown variables in a separate section, backup first, dry run | 1.27 |

## 10. Admin access

| Feature | Description | Version |
|---|---|---|
| Double protection | Admin UI only reachable with an admin device certificate, plus a password. Tesseract's own sign-in, independent of the Authelia middleware for hosts | 1 (password) / 2 (mTLS) |
| SSO for admins | Sign in to the admin interface via OpenID Connect (Authelia, Keycloak, Authentik, Dex …); admin by group or approved email. Only concerns administrators, not people with access to hosts. If turned on, the admin device certificate is still required | 1.3 |
| Passkey | Sign in via WebAuthn (fingerprint, face, security key) in addition to or instead of a password; password sign-in can be turned off | 1.3 |
| People by certificate | Individual people may open Tesseract – only by device certificate, without a password. Roles Read, Own services (only granted hosts), Admin; checked on every request, revoked devices lose access immediately; audit log with person and device; “My access” page ([anmeldung.md](anmeldung.md#people-by-device-certificate)) | 1.24 |
| Stay signed in | 30 days per device | 1 |
| Password reset | Only locally on the controller: `tesseract admin reset` | 1 |

## Web interface

| Feature | Description | Version |
|---|---|---|
| DNS record for the Tesseract domain | So that nodes find the controller by name: CNAME or A/AAAA (IPs of the local node) at Cloudflare, never via the proxy; updated on start and when the node gets new IPs | 1.10 |
| Web interface only from certain networks | `TESSERACT_ADMIN_NETWORKS` (default: all networks): from other networks Caddy drops the connection, before sign-in and certificate. Invitations and renewal stay reachable, the agent interface optionally (`TESSERACT_AGENT_API_PUBLIC`, default on). Can be combined with “Admin certificate only” | 1.7 / 1.10 |
| Automatic GeoIP | `TESSERACT_GEOIP_AUTO=dbip`: the controller downloads DB-IP Lite, checks it, renews it monthly and uses it without a restart; status and “Update now” under Settings › Metrics, attribution below the map | 1.8 |
| Numbers in the sidebar | Number of proxy hosts, users, devices and nodes next to the menu items | 1.14 |
| Overview | Key figures with history (requests, denied, hosts, nodes, devices, certificates), traffic of the last 24 h, services with their state, notes on outages, drift and requests; nodes, expiring certificates, bans, events | 1 / 1.18 |
| Multilingual (German, English) | Language by browser, adjustable in the profile and on the sign-in page; numbers, dates and countries in the selected language; API errors translated; public pages by browser language, “No access” page by `Accept-Language`; notifications in an adjustable language. Further languages via a translation file ([frontend.md](frontend.md#languages-i18n)) | 1.25 |
| Open hosts directly | Icon next to the domain in the host list, overview and host header opens the service in a new tab | 1.44 |
| Port overview | “Ports” on the Proxy hosts page: used ports per server from hosts (including disabled ones and drafts), manually reserved ports and published Docker ports (where the Docker connection is active); search and suggestion of a free port that is briefly checked at the server first. When creating and editing, a check warns if another host uses the same address and port. `localhost` and container names count per node | 1.48 |
| Sort the host list | Clicking a column heading sorts by domain, target, node, access, requests or status (unreachable first), a second click reverses it; IP addresses and ports by numeric value. The browser remembers the choice; on phones via “Sort by” | 1.47 |
| Notes on hosts | Short bullet points per host (Host › General), display only: no version, no apply, changes in the audit log; as an icon with a tooltip in the host list and searchable | 1.44 |
| Preview image of the hosts | Optional service (Gotenberg, Compose profile `preview`) captures the target daily and on demand, on further nodes via the agent; separate network without access to Caddy's admin API | 1.45 |
| Light and dark mode | Follows the system setting; adjustable in the profile (like system, light, dark), remembered per browser | 1.5 / 1.26 |
| Favicon | Logo as an SVG icon for tabs and bookmarks | 1.5 |
| Mobile view | Whole control panel on phone and tablet: menu button instead of sidebar, tables as cards, swipeable tabs, charts and map by tapping, touch targets from 44 px ([#37](https://github.com/HiCubeBot/tesseract/issues/37)) | 1.31 |
