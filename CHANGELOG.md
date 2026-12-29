# Changelog

**English** · [Deutsch](CHANGELOG.de.md)

All notable changes. Format based on [Keep a Changelog](https://keepachangelog.com/en/),
versions follow [Semantic Versioning](https://semver.org/). Upgrade notes:
[docs/en/operations.md](docs/en/operations.md#updating-upgrade-path).

## [Unreleased]

### Added
- **Changelog in English** (`CHANGELOG.md`), the German version is now `CHANGELOG.de.md`. Release notes
  on GitHub contain both languages.
- The README states right at the top that Tesseract was created with the help of AI (Claude Code).

## [1.50.1] – 2026-12-29

### Added
- **Documentation in English** under `docs/en/`, with a language switch on every page. Roadmap, changelog
  and the old audit report stay in German.
- `node scripts/docs.mjs` checks both versions, internal links and anchors, also in the CI.

### Changed
- **README in English and German**, shorter and up to date, with a comparison, optional services and new
  screenshots in both languages. Development details have moved to `docs/en/contributing.md`.
- German documentation brought up to date, including architecture, storage of device keys and switching
  the root CA. `.env.example` lists the `grafana` profile.

### Fixed
- English web interface: filters in logs, map and audit log, protection in the host list and attack types
  in the statistics were still in German.

## [1.50.0] – 2026-12-29

### Added
- **Settings › Privacy:** a checklist of the personal data Tesseract stores and for how long. “Apply
  recommended settings” first shows a preview with the number of affected entries and only deletes after
  confirmation. Nothing changes by itself after the update. Not a substitute for legal advice.
- New settings, also for existing data: shorten IP addresses after a time limit, mask parameters in URLs,
  count visitors without their address, time limits for the audit log and Caddy's log files, shortened
  addresses for the external log store.
- **Data export and erasure per person** (Users › person): all data as JSON or CSV; “Delete with all
  traces” also replaces the name in the audit log with a pseudonym.

### Changed
- The audit log can be given a time limit. The checksum chain can still be verified.

## [1.49.0] – 2026-12-29

### Added
- **Status of the integrations:** Gotenberg, Anubis, Authelia, Loki/VictoriaLogs and Cloudflare show
  directly on their card whether they are reachable – with reason and next step, e.g. that the name was
  not found and whether the Compose profile is enabled. Checked after saving, when opening the page and
  on demand, even with an address that has not been saved yet.
- Gotenberg, Anubis and Authelia are checked from every node whose hosts use them (on further nodes from
  agent 1.49). Tesseract recognises if a different service is running at the address.
- Docker labels and IP lists show their last sync in the same style.

## [1.48.0] – 2026-12-29

### Added
- **Port overview** (Proxy hosts › Ports): used ports per server with search. Tesseract suggests a free
  port and briefly checks whether something already answers there. Ports for other services can be
  reserved with a note; with the Docker connection, published container ports count too (agent nodes from
  agent 1.48).
- **Warning about a port used twice:** when creating and editing a host, a check shows which host uses the
  same address with the same port and offers the next free one.

## [1.47.1] – 2026-12-29

### Fixed
- **No more large gaps** on the overview and under Settings › General: the cards are arranged in
  independent columns (three at most), the traffic chart fills the height next to “Services”, and “Recent
  events” shows six entries – all others are in the audit log.

## [1.47.0] – 2026-12-29

### Added
- **Sort the host list:** clicking a column heading sorts by domain, target, node, access, requests or
  status, a second click reverses the direction. IP addresses and ports are sorted by numeric value. The
  browser remembers the choice; on phones via “Sort by”.
- The host list marks services that are unreachable according to the uptime monitor.

## [1.46.2] – 2026-12-28

### Changed
- **Clear errors for email notifications** instead of “email: timed out”: the message says whether the
  mail server is unreachable, the encryption does not match the port or the sign-in was rejected, and
  what to check.
- When you change the encryption, the usual port changes with it (587, 465, 25).

## [1.46.1] – 2026-12-28

### Fixed
- **Internal networks were lost after a restart or update** if `.env` contained
  `TESSERACT_INTERNAL_NETWORKS=` without a value. Empty values no longer fix anything; the same goes for
  proxies, ACME email and log retention.

### Changed
- Internal networks and proxies fixed via `.env` are locked in the web interface, with a note about the
  variable – previously, changes disappeared on the next start.

## [1.46.0] – 2026-12-28

### Added
- **Who is asking?** New tab Statistics › Senders and a section in the statistics of every host: requests
  by type (browsers, apps, AI, search engines, SEO, link previews, monitoring, scanners, browsers from
  data centers …), by service (e.g. GPTBot, ClaudeBot, Googlebot) and by company or network operator, plus
  the most frequent addresses. Also works for older entries.
- **IP lists for classification** (Settings › Integrations, can be turned on individually, renewed daily):
  published addresses of Google, Bing, Apple, DuckDuckGo, OpenAI, Perplexity and Common Crawl verify
  whether a bot is genuine; Spamhaus DROP, FireHOL Level 1, Blocklist.de and Tor exits mark suspicious
  addresses; a list of data centers recognises servers and VPNs. None of this blocks anything.

## [1.45.0] – 2026-12-28

### Added
- **Preview image per host** (Host › General): an optional service (Gotenberg, Compose profile `preview`)
  captures the target daily and on demand; on further nodes the agent does this. Turn it on under
  Settings › Integrations › Preview images
  ([guide](docs/en/deployment.md#preview-images-of-the-hosts-optional)).
- New services and networks in `compose.yaml` and the node template – for preview images on existing
  installations, take over these files.

## [1.44.0] – 2026-12-28

### Added
- **Open hosts directly:** an icon next to the domain opens the service in a new tab – in the host list, in
  the overview under “Services” and in the header of the host pages.
- **Notes on hosts:** short bullet points under Host › General, saved immediately, without a new version
  and without applying to Caddy. The host list shows them as an icon with a tooltip, and the search finds
  them.

## [1.43.1] – 2026-12-28

### Fixed
- **“Node disconnected” although the node is online:** if the agent received a non-JSON response while the
  controller was restarting, its config loop ended silently. It kept reporting its status (online) but no
  longer fetched configs or checks. The loops now catch every error and try again.
- **Uptime monitor:** if a connected node delivers no check results, the old state “unreachable – node
  disconnected” no longer remains. Instead, the overview shows a note per node that its monitoring is
  disrupted.
- Host › History: hosts without a saved version show a note instead of an empty card.
- “Maintenance” button without an ellipsis; truncated states under Statistics › Operations are shown in
  full in the tooltip.

**Note:** update or restart the agent once on affected nodes.

## [1.43.0] – 2026-12-10

### Added
- **More statistics about people** ([#53](https://github.com/HiCubeBot/tesseract/issues/53)):
  - New tab **Users › person › Statistics**: requests and data over time with the previous period (select a
    range by dragging, as under Host › Statistics), used services with share and last use, comparison of
    devices with system and browser or app from the user agent, heatmap weekday × time, denied by reason,
    host sign-ins (success, failures, factors) and locations.
  - **My access** shows the same statistics for your own person (also for the role “Own services”).
  - **Statistics › Usage** extended: active people per day and week, new people and devices, unused for
    14/30/90 days (for cleaning up), certificates expiring soon with last use, host sign-ins, ranking by
    requests or data, filter by group.
  - Works with SQLite, Loki and VictoriaLogs. API: `/api/stats/person`, `/api/stats/me`,
    `/api/stats/people`.
  - Log search: `person:anna` (or `person:"Anna Muster"`).

## [1.42.0] – 2026-12-10

### Added
- **Locations and unusual location changes** ([#52](https://github.com/HiCubeBot/tesseract/issues/52)):
  - New tab **Users › person › Locations**: map, places with network operator and devices, history by device,
    IP address and hour (with a link to the logs of that hour), warnings.
  - Recorded when reading the access logs (devices with a certificate) and on host sign-in (people without
    a certificate) – with SQLite, Loki and VictoriaLogs.
  - Detection: impossible travel (> 900 km/h, adjustable; tolerance for mobile networks and VPN),
    simultaneous use of a device, new country, new network operator, access from a data center. Known
    networks and private addresses never count.
  - Reaction per rule: off, show only, notify (new event “Unusual location change”) or **suspend the
    device** – the certificate stays valid, Caddy does not let the device through until it is released, and
    the person's host sign-ins end.
  - “Known” (country or network operator counts as normal for X days) and “Resolved”; everything in the
    audit log. Open warnings and suspended devices are listed under Users.
  - Settings › General › Locations; turning it off deletes all location data. Retention like the logs.
    Documentation with a privacy section: [docs/en/standorte.md](docs/en/standorte.md).

### Upgrade
- After the update, recording is on and every rule is set to “show only” – nothing is suspended and nothing
  is reported until you change this under Settings › General › Locations.

## [1.41.0] – 2026-12-10

### Added
- **Select a period by dragging in the chart** ([#51](https://github.com/HiCubeBot/tesseract/issues/51)):
  - In the line and column charts of Host › Statistics, Statistics › Traffic, Security and Bot protection,
    drag a period with the mouse button held down, as in Grafana. On touch devices, long press and drag or
    use two fingers.
  - The range applies to the whole page (key figures, origin, paths, denied) and appears as a chip next to 24
    hours, 7 days, 30 days (“Sat 19:00 – 21:00 ✕”), with **Back** and **Zoom out**.
  - Finer steps for short ranges: up to 2 hours per minute, up to 8 hours per 5 minutes.
  - Period in the URL (`?from=…&to=…`) for sharing.
  - Clicking a bar or point opens the logs of exactly this time window; the logs page shows the window as a
    chip.
  - API: `/api/stats/{host,traffic,security,bots,geo,countries}` and `/api/logs` accept `from` and `to`, for
    SQLite, Loki and VictoriaLogs. The previous period has the same length and lies directly before.

### Fixed
- SQLite: time series were grouped per second instead of per hour (floating-point division); the results were
  correct, but the queries were unnecessarily large.
- Loki: time series are now aligned to the step size (not only to the full hour).

## [1.40.0] – 2026-12-10

### Added
- **Maintenance windows in the uptime monitor** ([#54](https://github.com/HiCubeBot/tesseract/issues/54)):
  - Per host under General › Monitoring: recurring windows (daily or on certain weekdays, also past midnight
    such as 23:30–01:00) and one-off windows with a date, each with a note, plus an optional grace period in
    minutes.
  - During the window the monitor keeps checking but reports nothing. An outage counts as “Maintenance”, not
    as an incident, and not against availability (Statistics › Operations, status page).
  - If the service is still unreachable after the window (including the grace period), it is reported as
    usual.
  - Times apply in the controller's time zone, new: `TESSERACT_TIMEZONE` (otherwise `TZ`, otherwise UTC). When
    the clocks change, a window keeps its local time.
  - Host list (“Maintenance until 00:45”), Statistics › Operations and the status page show the current window,
    the host page shows the next windows. Changes are recorded in the audit log and the history.
  - The maintenance mode from #48 still suppresses the notifications.
  - Details: [docs/en/operations.md](docs/en/operations.md#maintenance-windows-in-the-uptime-monitor).

### Note
- Database migration `0039` (columns `monitor_windows`, `monitor_grace` on `hosts`).

## [1.39.0] – 2026-12-09

### Added
- **Maintenance mode** ([#48](https://github.com/HiCubeBot/tesseract/issues/48)):
  - Maintenance per host (header of the host page) or for several hosts (selection in the host list),
    immediately or scheduled with start and end, for the whole host or only certain paths.
  - Visitors get `503` with `Retry-After` and a freely designed maintenance page: Markdown or your own HTML,
    embedded logo and files (up to 1 MB), countdown, German/English, preview in the editor, strict content
    security policy.
  - Templates under Settings › Maintenance pages (standard, planned maintenance, relocation).
  - Exceptions: admin devices, the host's approved devices, internal networks, IP lists, paths.
  - The uptime monitor reports no outage during maintenance; the status page shows current and planned
    maintenance.
  - Audit log and – optionally – notifications “Maintenance started”/“Maintenance ended”.
  - Details: [docs/en/operations.md](docs/en/operations.md#maintenance-mode).

### Note
- Database migration `0038` (new columns on `hosts`, table `maintenance_templates`).
- A scheduled start and end need a running controller.

## [1.38.0] – 2026-12-09

### Added
- **Update nodes from the controller** ([#30](https://github.com/HiCubeBot/tesseract/issues/30)):
  - Nodes shows “Update available” if an agent is older than the controller, with an overview and **Update
    all** at the top and **Update** per node.
  - New optional service `updater` on the nodes (Compose profile `updater`, turn on with
    `node.sh --update --updater`): sets the version in `.env`, pulls the images, restarts Caddy and the agent,
    and restores the old version if the new agent does not report back within 3 minutes. The agent itself gets
    no access to Docker.
  - Staggered: only one node at a time; if one fails, the others stay unchanged.
  - Without the updater, Nodes shows the command for updating by hand.
  - Audit log (start, success, errors) and notifications “Node updated”, “Node update failed” and – after 3
    days – “Node outdated”.

### Note
- The updater mounts the Docker socket (root rights on the node) and is therefore turned off until `--updater`
  is set. Details: [docs/en/agent.md](docs/en/agent.md#updating-nodes-from-the-controller).
- Existing nodes need to be updated to this version by hand once (with `--updater`); after that it works from
  the controller.

## [1.37.0] – 2026-12-09

### Added
- **Map reworked** ([#50](https://github.com/HiCubeBot/tesseract/issues/50)):
  - From zoom 3 the map loads more precise borders (Natural Earth 50m) – small countries such as Luxembourg,
    Malta or Singapore are visible and clickable, and so are points.
  - **Countries coloured** by count (logarithmic, with a legend); display as points, countries or both.
  - With “All”, a **red ring** shows the share of denied requests per point.
  - **Filter by host**; Host › Statistics links directly to the host's map.
  - **Click a city or network operator:** requests, denied and the most frequent addresses, each with a link to
    the logs and “Block” (the IP or its /24 or /64, 24 hours).
  - New search terms in the logs: `city:Karlsruhe`, `asn:AS3320`.
  - Full screen, keyboard control (arrows, +/−, 0, Esc), table as an accessible alternative, better contrast in
    dark mode, compact controls on phones.

## [1.36.0] – 2026-12-09

### Added
- **Grafana dashboards in the repository** ([#49](https://github.com/HiCubeBot/tesseract/issues/49)):
  - `docker/grafana/dashboards/` with dashboards for Prometheus (nodes and versions, requests, errors,
    certificates), Loki and VictoriaLogs (requests per host, denied by reason, WAF rules, countries, top IPs,
    network operators, response times, logs). Variables for data source, node and host, no hard-coded UIDs.
  - **Paths of the requests** as a Sankey diagram: origin (certificate, named network, LAN, internet) → host →
    result (let through, WAF, mTLS, IP …).
  - Optional **Grafana in the Compose stack** (profile `grafana`) with provisioning for data sources and
    dashboards; the plugins are installed on start.
  - The download under Settings › Metrics delivers exactly these files (also for Loki and VictoriaLogs), verified
    by a test.
- New metrics: `tesseract_node_info` (agent and Caddy versions per node),
  `tesseract_certificate_expiry_timestamp_seconds` (CA, node certificates, uploaded certificates).
- Label `origin` on `tesseract_requests_total` and field `origin` for Loki/VictoriaLogs.

### Changed
- VictoriaLogs in the Compose stack is v1.54.0 by default (required by the Grafana plugin).

## [1.35.1] – 2026-11-30

### Fixed
- **Access rights gone after every update:** for some migrations, SQLite rebuilds the `hosts` table (new table,
  copy data, delete the old one, rename). Because foreign keys were active, removing the old table deleted all
  dependent rows via `ON DELETE CASCADE`: the hosts' grants, path rules, areas, network rules and version
  history. Migrations now run with foreign keys turned off, and Tesseract then checks the references
  (`PRAGMA foreign_key_check`). A test migrates a database with grants from 0032 to the current state.

### Upgrade
- The update does not restore grants, areas and versions that are already lost. Either grant them again under
  Access, or restore a backup from **before** the last update (Settings › Backup) and then update to 1.35.1.

## [1.35.0] – 2026-11-30

### Added
- **Networks and security by network** ([#39](https://github.com/HiCubeBot/tesseract/issues/39)):
  - The IP lists are now called **Networks** and have an optional note (e.g. “VLAN 20, switch in the basement”);
    a network can have several ranges. All existing lists are kept, and “Internal networks” and trusted proxies
    still use them.
  - **Networks per host** in addition to the central ones.
  - Host › Security › **different settings by network (advanced)**, off by default: rules in a fixed order network
    → access (public, certificate only, blocked), grants, WAF mode and paranoia level, host sign-in, Authelia –
    plus “Everyone else” with the host's settings. The first matching rule applies, and areas still apply.
  - Networks without a certificate requirement: during the handshake, Caddy only asks for the certificate and
    checks per request.
  - The applied network rule is in the access log (also Loki/VictoriaLogs) and can be searched with `net:`.

### Upgrade
- Database migration `0036`.

## [1.34.0] – 2026-11-30

### Added
- **Host sign-in with passkey / hardware token** ([#42](https://github.com/HiCubeBot/tesseract/issues/42)):
  - WebAuthn keys belong to the person, several are possible (e.g. main and spare token). Register via the setup
    link (“Add security key” or “Passkey on this device”), remove by the person or the admin.
  - Per host: shared password on/off and factor of the person – none, TOTP, passkey or “TOTP or passkey”. The
    token thus works as a second factor after the password or passwordless.
  - Option “Hardware tokens only”: synced passkeys then do not count (flag “backup eligible”).
  - Same WebAuthn basis as the admin passkeys; the RP ID is the controller domain. Because the sign-in page runs
    there, a passkey works for hosts under all domains.
  - Audit log for added and removed keys, sign-ins with `passkey`/`passkey_hw`.

### Upgrade
- Database migration `0035`.

## [1.33.0] – 2026-11-30

### Added
- **Host sign-in with TOTP** ([#41](https://github.com/HiCubeBot/tesseract/issues/41)):
  - TOTP belongs to the person and works for all hosts. Set up via a setup link (Users › person, 7 days, with QR
    code): the person scans the QR code with their authenticator app and gets 10 recovery codes. Reset by the
    admin.
  - Selectable per host: password, password + TOTP or only TOTP. The people granted access to the host may sign
    in (name or email + code).
  - Secret encrypted in the database, every code valid only once, throttling per person (10 failed attempts in 15
    minutes) in addition to throttling per IP and host.
  - “Remember this device for 30 days”: further hosts with TOTP no longer ask for a code on this device; a host's
    password still only applies to that host.
  - The service receives the person as `Remote-User`/`Remote-Email`.
  - Audit log with person, recovery codes and changes to TOTP.

### Upgrade
- Database migration `0034`. The setup link `/a/*` and `/api/account/*` are public on the controller domain.

## [1.32.0] – 2026-11-30

### Added
- **Host sign-in by Tesseract** ([#40](https://github.com/HiCubeBot/tesseract/issues/40)): a host can be protected
  with a shared password – without Authelia and without a device certificate (Host › Security › Host sign-in).
  - Caddy asks the controller via `forward_auth`. Without a sign-in, the visitor is sent to a plain sign-in page
    under the controller domain (`/h/<id>`) and then back to the host with a one-time code. Agent nodes reach the
    controller via `TESSERACT_DOMAIN`.
  - Session cookie only for the host domain (`__Host-`, `Secure`, `HttpOnly`, `SameSite=Lax`), duration 1 hour to
    30 days, sign out under `/.tesseract/auth/logout`. A new password ends all sign-ins.
  - Against CSRF and login CSRF: origin check when signing in, one-time code bound to a state cookie of the
    browser. Redirects only go back to paths of the host (no open redirect).
  - Throttling (5 failed attempts per IP and host in 15 minutes), failed attempts count towards the auto-ban, audit
    log `host_login`/`host_login_failed`/`host_logout`.
  - Can be turned on or off per area, e.g. `/api` without sign-in; new log reason “not signed in”.

### Upgrade
- Database migration `0033` (runs on start). The sign-in page `/h/*` and `/api/hostauth/*` are public on the
  controller domain, even with `TESSERACT_ADMIN_NETWORKS`.

## [1.31.1] – 2026-11-29

### Fixed
- **Host statistics “Error 500” with VictoriaLogs or Loki:** if a host has no matching entries in the period or
  previous period (e.g. new or rarely used hosts), the log store returns `NaN` for medians and sums. That aborted
  the evaluation. Such values now count as “no data”.

## [1.31.0] – 2026-11-29

### Added
- **Mobile view for the whole control panel** ([#37](https://github.com/HiCubeBot/tesseract/issues/37)):
  - Below 820 px width, a top bar with a menu button; the sidebar slides in from the left and closes when changing
    pages, with Escape or by tapping next to it.
  - Tables become cards on phones (up to 640 px): one block per row, with the column name before the value. Cross
    tables (access matrix, usage) scroll within their frame.
  - Tabs (statistics, settings, host) stay on a single swipeable line, and the active tab is visible.
  - Save bar of the host on one line, availability under Statistics › Operations with the name above the bar.
  - Charts and origin map by tapping: values appear on tap; on the map, vertical swiping scrolls the page and two
    fingers zoom.
  - Profile and sign-out buttons with a 44 px touch area. Checked at 360, 390 and 768 px, light and dark – no page
    scrolls horizontally.

## [1.30.2] – 2026-11-26

### Fixed
- **Web interface on the go by certificate – “Empty Response” without a certificate prompt:** with
  `TESSERACT_ADMIN_NETWORKS`, Caddy also dropped the web interface's HTTP redirect (port 80) for requests from
  outside. Anyone who opened the address without `https://` (or from the history with `http://`) never got to the
  certificate prompt – there is no certificate over HTTP. If there are people with access by device certificate, port
  80 now always redirects to HTTPS; there, Caddy still drops strangers without a certificate.

## [1.30.1] – 2026-11-26

### Fixed
- Key figure cards without a trend line (e.g. Statistics › Operations): the subtitle stuck to the bottom edge and was
  cut off. The bottom spacing is now only omitted if a trend line ends flush.

## [1.30.0] – 2026-11-26

### Added
- **Statistics › Bot protection:** a separate tab for Anubis – challenged, rejected, passed (with rate) and “never
  passed” (checked addresses that never solved the challenge – mostly bots without JavaScript), each compared with the
  previous period and with history. Also per host, countries of origin, intercepted clients (user agent recognised as
  bot, app or browser) and the most frequent addresses with their result. Period 24 h / 7 / 30 days, per node. A note
  appears if Anubis is not set up yet or no host is protected.

## [1.29.2] – 2026-11-26

### Fixed
- **Anubis did not start:** `cannot create config "tesseract_anubis-policy" in read-only service anubis`. Compose
  writes the bundled policy (`configs: content`) into the container when creating it – that does not work if it is
  read-only. `read_only` has been removed from the Anubis service (controller stack and node template); no new
  privileges and no capabilities remain.

## [1.29.1] – 2026-11-26

### Changed
- **`.env.example` in English and plain ASCII** – umlauts and special characters caused problems in nano and others.
  Your own `.env` files stay as they are; `tesseract env migrate` takes all values over into the new template.
- **Compose profiles by default:** `COMPOSE_PROFILES=anubis,victorialogs` is in the template, plus a short overview of
  all profiles (`anubis`, `victorialogs`, `loki`, `docker`). VictoriaLogs is already connected there
  (`TESSERACT_LOKI_URL`, `TESSERACT_LOKI_KIND`) so that the container actually receives entries. If you migrate, you get
  both as new entries – look at the dry run first.
- Documentation: migrating `.env` step by step with an explanation of the Docker command.

## [1.29.0] – 2026-11-26

### Added
- **Bot protection with Anubis** ([#29](https://github.com/HiCubeBot/tesseract/issues/29)): can be turned on per host
  under Security, optionally only for certain paths. Browsers solve a short proof-of-work challenge before reaching the
  service, while AI crawlers and scrapers become expensive to run or are rejected.
- One Anubis per node (Compose profile `anubis`, also on agent nodes), Caddy asks via `forward_auth` – one container for
  all hosts. Bundled policy = Anubis' default, but `DENY: 403` (with `forward_auth`, 200 would mean “let through”).
- Exceptions without a check: paths per host (apps, APIs, WebDAV), devices with an approved certificate, internal networks
  (can be turned off) and wanted bots by user agent (Settings › Integrations). Order: IP filter → certificate → WAF → bot
  protection → Authelia → service.
- Reason “Bot protection” in logs, statistics and map; Statistics › Security shows checked, rejected and passed requests.
  Docker label `tesseract.bot`; migration 0032
- `.env`: `ANUBIS_DIFFICULTY`, `ANUBIS_KEY`, `ANUBIS_VERSION`

## [1.28.0] – 2026-11-26

### Added
- **WAF rules** ([#36](https://github.com/HiCubeBot/tesseract/issues/36)): new page with all rules of the OWASP CRS –
  category, message, paranoia level, severity, tags – and their hits in the last 24 h, 7 and 30 days; search and filters
  (category, level, only with hits). Per rule: affected hosts, paths and fields, active exceptions.
- The catalogue is generated during the image build from the CRS files of the coraza-caddy version in the Caddy image
  (`backend/scripts/crs_catalog.py`); coraza-caddy is pinned for this (v2.6.2, CRS 4.25.0). A test checks that catalogue
  and Caddy image match.
- **Central exceptions:** overview across all hosts and areas, with comment, author, date and optional expiry (after which
  the rule applies again, with an audit entry).
- **Targeted exceptions:** turn off a rule only for one field (`ARGS:content`, `REQUEST_HEADERS:User-Agent`,
  `REQUEST_COOKIES:sid` …) and/or only below a path instead of entirely – as `ctl:ruleRemoveTargetById`/`ruleRemoveById`
  before the CRS, with target and path strictly checked.
- Log entries remember the affected field (“found within ARGS:q”); creating a targeted exception for a false positive
  suggests field and path. Rule IDs in logs, statistics and Host › Security lead to the rule. Migration 0031

## [1.27.0] – 2026-11-26

### Added
- **Migrate `.env` after an update** ([#35](https://github.com/HiCubeBot/tesseract/issues/35)):
  `tesseract env migrate .env [--dry-run]` rebuilds `.env` based on the current `.env.example` and takes over all your own
  values exactly. Variables commented out in the template are activated if they were set; unknown ones go into a section
  for custom/outdated entries at the end; a backup `.env.bak-…` is made first. Secrets are masked in the output. The
  `.env.example` is now in the image (`/app/.env.example`) – for the call via Docker see
  [docs/en/operations.md](docs/en/operations.md#migrating-env-after-an-update).

## [1.26.4] – 2026-11-25

### Fixed
- **Phone does not ask for the certificate (“Empty Response” on the go):** over HTTP/3 (QUIC), browsers do not send client
  certificates and do not show a selection either. Where the certificate is only requested optionally (web interface,
  notice page, internal without certificate), the request silently arrived without a certificate and was dropped from
  outside. As soon as a host asks for client certificates, Caddy now only speaks HTTP/1.1 and HTTP/2.
- Log view: shows the protocol (HTTP/1.1, 2 or 3) of a request.

## [1.26.3] – 2026-11-25

### Fixed
- **Access by device certificate on the go:** with `TESSERACT_ADMIN_NETWORKS`, Caddy dropped every connection from outside,
  even for people with “Access to Tesseract” (“Empty Response”, e.g. over mobile data). Their devices are now exempt –
  recognised by the certificate's fingerprint. For everyone else, including password sign-in, the admin networks still
  apply.

## [1.26.2] – 2026-11-25

### Fixed
- **New device does not get through despite being granted access:** if a device had opened a host without a certificate
  before (e.g. the “No access” page), the browser resumed this TLS session on every new connection – without a certificate,
  even after one was installed. Only reloading the Caddy config (e.g. removing and re-adding the grant) helped. Hosts with a
  notice page, “from internal networks without certificate” or public paths were affected. Tesseract now turns off TLS
  session resumption as soon as a host asks for certificates, and closes the connection after a rejection (“No access”) –
  the next request starts with a certificate.

## [1.26.1] – 2026-11-25

### Fixed
- **QR codes could not be scanned:** the SVG had a fixed size without a `viewBox` – when scaled down, the browser cut off the
  right and bottom. It is now scalable with a quiet zone of 4 modules, sharp edges and slightly larger (certificate to the
  phone 200 px, invitation 180 px).

## [1.26.0] – 2026-11-25

### Changed
- **Profile instead of a button bar:** there are only two buttons left at the bottom of the sidebar – profile and sign out.
  The new Profile page (`#/profile`) shows the account and sets language (like browser, Deutsch, English) and colour scheme
  (like system, light, dark); for admins with links to password and passkeys. Also for people signed in by device
  certificate.

## [1.25.1] – 2026-11-25

### Added
- **Unrevoke devices:** revoked devices can be allowed again under Devices – the existing certificate is then valid again for
  all grants (audit `device_unrevoked`). Not possible while the person is blocked or their device quota is full.

### Fixed
- Device list: “Certificate” is now available for every device that is not revoked. Without a stored copy (issued before 1.22
  or “Keep” turned off), the button offers to issue a new one.
- Nodes: “Add node” appeared twice – now only at the top.
- Statistics › Map: with “All”, the tooltip shows “… requests” instead of “… denied”, with “Accepted” “… accepted”.
- Translation: selection All/Denied/Accepted, “unlimited” and the empty map text.

## [1.25.0] – 2026-11-25

### Added
- **Multiple languages** ([#31](https://github.com/HiCubeBot/tesseract/issues/31)): the web interface is available in German
  and English. The language follows the browser and can be switched in the sidebar (DE/EN) and on the sign-in page; numbers,
  dates and country names in the selected language. API errors, events and metrics are translated too.
- Public pages (invitation, renewal, status page) follow the browser language; Caddy's “No access” page is in German or
  English according to `Accept-Language`.
- Notifications (ntfy, email, webhook) in an adjustable language: Settings › Notifications.
- For developers: texts via `t('…')` with German as the key, translations in `frontend/src/lib/i18n/en.json`;
  `npm run check` reports new fixed texts and missing translations
  ([docs/en/frontend.md](docs/en/frontend.md#languages-i18n)).

## [1.24.0] – 2026-11-25

### Added
- **Access to Tesseract for individual people – only via mTLS** ([#33](https://github.com/HiCubeBot/tesseract/issues/33)):
  under Users › person › “Access to Tesseract”, choose the role – Read, Own services or Admin (default: no access). The person
  then opens the web interface from any of their active devices, without a password or sign-in form. The controller recognises
  device → person → role on every request; revoked or expired devices lose access immediately. Permissions are checked
  centrally (allow list), and the web interface only shows what the role may do.
- “Own services” only sees granted hosts (statistics, history); new page “My access” with role, own devices and granted
  services.
- The audit log shows person and device instead of “admin”, e.g. `Anna (iPhone)`.
- With “Admin certificate only” for the web interface, Caddy also lets these people's devices through.
- `/api/auth/me` returns role, person and device; migration 0030

## [1.23.0] – 2026-11-25

### Added
- **robots.txt per host** ([#32](https://github.com/HiCubeBot/tesseract/issues/32)): Caddy answers `/robots.txt` itself, before
  certificate and WAF – the service does not have to do anything. Under Host › Security › robots.txt: allow all, deny all, deny
  AI crawlers (search engines stay allowed), block only certain paths, or custom text with syntax check and preview; optional
  `Sitemap:`. The service's own robots.txt can be loaded as a starting point.
- Settings › General › robots.txt: default for new hosts, list of AI crawlers and “deny all” for hosts with a certificate
  requirement (on by default – mTLS hosts without their own setting return `Disallow: /` instead of the “No access” page).
- Docker label `tesseract.robots` (`off`, `allow`, `deny`, `deny-ai`); migration 0029

## [1.22.1] – 2026-11-25

### Fixed
- **Error 421 when changing pages:** with a wildcard certificate, browsers sometimes send requests to Tesseract over a
  connection of another host that is still open. With client certificates, Caddy rejects this with 421 (Misdirected Request) –
  rightly, otherwise mTLS could be bypassed – and browsers do not retry by themselves. The web interface now automatically
  repeats such requests over its own connection; F5 is no longer needed.

## [1.22.0] – 2026-11-24

### Added
- **Retrieve device certificates again later:** the `.p12` of new and renewed devices is kept encrypted together with its
  password. Under Devices › “Certificate” you can download it again at any time, show the password or delete the copy (the audit
  log records every retrieval). Can be turned off under Settings › Certificate authority; turning it off deletes all copies, and
  revoked devices lose theirs immediately. Devices from before 1.22 have no copy – use “Renew” once
- **To the phone by QR code:** after issuing, renewing or retrieving, a button creates a download link (15 minutes, at most 3
  downloads, no password in the link) – scan it with the camera, and the `.p12` lands directly on the phone (`/api/dl/…`);
  migration 0028

## [1.21.0] – 2026-11-24

### Added
- **Tesseract itself may access:** the controller now has its own client certificate from the certificate authority (valid for 1
  year, renews itself, also after switching the intermediate certificate) and uses it for notifications to ntfy and webhooks. For
  hosts with a certificate requirement, it can be allowed under Access (“Tesseract itself may access”) – regardless of IP address
  and Docker network, without having to allow the Docker network as internal; migration 0027

## [1.20.1] – 2026-11-24

### Fixed
- **ntfy behind Tesseract with WAF:** messages were lost with “403” because Coraza (rule 920340, content without `Content-Type`)
  blocked them. Tesseract now sends `Content-Type: text/plain; charset=utf-8`
- **ntfy: clear error message instead of “Client error '403 Forbidden'”** – says whether the sign-in is missing, the user has no
  write permission for the topic (with the matching `ntfy access …` command) or the response does not come from ntfy at all but
  from a proxy in front of it
- ntfy with **user and password**: the access token field now also accepts `user:password` (basic auth) instead of a token `tk_…`

## [1.20.0] – 2026-11-23

### Changed
- **Public status page only on request:** Settings › General turns on the public status page, **it is off by default**. While it is
  off, `/api/status` answers with 404, and Caddy does not let `/status` and `/api/status` past `TESSERACT_ADMIN_NETWORKS` or the
  admin certificate. If you have used the status page since 1.17, you need to turn it on once after the update

## [1.19.0] – 2026-11-23

### Added
- **Clickable countries on the map:** clicking a country (or in the list of countries) zooms in, highlights it and shows requests,
  denied, the most frequent targets and a link to the log entries next to it; cities and network operators then only for this
  country. Clicking again or “×” clears the selection. The small map under Security and the lists of countries under Security and in
  the host statistics open the map directly with the country (`#/stats-map?country=DE`, `GET /api/stats/geo?country=DE`)

## [1.18.0] – 2026-11-23

### Changed
- **Overview reworked:** key figures with history – requests and denied in the last 24 hours (compared with the previous day), active
  hosts (with unreachable ones from the uptime monitor), nodes online, approved devices, certificates expiring soon; every tile leads
  to the matching page. Traffic of the last 24 hours as a chart, “Services” with state and requests per host, a note about outages,
  “Everything is running” if there is nothing to do. Reloads every minute; applying the config again is only offered for nodes that
  need it

## [1.17.0] – 2026-11-23

### Added
- **Uptime monitor:** every minute Tesseract checks whether the nodes are connected and the hosts' targets respond – for the local node
  the controller itself, for agent nodes the agent (from the node, so also for internal targets). An outage counts from the second
  consecutive failure; start and end are recorded as an incident and in the audit log, with new notifications “Service unreachable” /
  reachable again. Can be turned off per host (General › Monitoring)
- **Statistics › Operations:** requests, data and denied since recording began, availability of nodes and hosts in the last 30 days as
  daily bars (no outage / under 30 min / 30 min or more), certificates (renewals, next expiries), records (busiest day, busiest hour,
  most data, largest wave of rejections, fastest and slowest host) and the latest outages (`GET /api/monitor`,
  `GET /api/stats/operations`)
- **Public status page** at `https://<TESSERACT_DOMAIN>/status`: selectable per host (with its own name), shows only name, current state
  and the availability of the last 90 days – no domains or addresses. Reachable without signing in, even with
  `TESSERACT_ADMIN_NETWORKS` (`GET /api/status`); migration 0026

## [1.16.0] – 2026-11-23

### Added
- **Statistics › Map:** a separate tab with a zoomable world map (mouse wheel, double-click, drag, pinch); nearby points are grouped
  depending on the zoom level (“Karlsruhe +8”). Next to it, rankings by country, city and network operator; filter All / Denied /
  Accepted, period, node (`GET /api/stats/geo`)
- **Cities and network operators:** `TESSERACT_GEOIP_AUTO=dbip-city` downloads the city database, `+asn` additionally the ASN database
  from DB-IP (e.g. `dbip-city+asn`); your own ASN file with `TESSERACT_GEOIP_ASN_DB`. Logs store city, coordinates and network operator
  (also in Loki/VictoriaLogs)
- **Whole period** under Traffic & performance: Tesseract aggregates every completed day into daily values per host and node (requests,
  data, status codes, protocols, clients, compression, visitors, median) and keeps them permanently – even when the individual entries
  are deleted after the retention period. Plus records (`GET /api/stats/records`); migration 0025

### Changed
- **Security:** key figures with history and change from the previous period – requests, denied, without certificate, blocked by Coraza
  (and only detected), by the IP filter, failed sign-ins to the web interface. Top denied IPs with city, markers “own” (addresses of
  approved devices or your own session) and “internal”, “Hide own”, and directly “Block”, or for your own addresses where the requests
  went
- **Traffic & performance:** key figures as for the hosts (requests, visitors, data, response time, server errors, compression) with the
  previous period; chart selectable per key figure; breakdown by status codes, HTTP version and clients (browsers, apps & API, bots);
  paths (visited, with errors), browsers/apps/bots by name, status codes with their meaning
- Charts label the time axis depending on the width so that nothing overlaps

## [1.15.0] – 2026-11-23

### Added
- **Statistics per host:** new “Statistics” tab on every host page – requests, visitors (distinct addresses without bots), data sent and
  received, response time (median, p95), server errors and share of compressed responses, each with the change from the previous period
  and a trend line. Plus requests per hour/6 hours/day with a dashed previous period, denied by reason, origin with denied requests per
  country, paths (IDs and images grouped) with errors, and the most frequently denied IPs to block (`GET /api/stats/host`)
- **Requests of the last 24 hours in the host list** with a trend line per host (`GET /api/stats/activity`)
- Logs additionally store bytes received, HTTP version and the compression of the response (also in Loki/VictoriaLogs); migration 0024
- Both work with SQLite and with Loki/VictoriaLogs through the same query layer

## [1.14.0] – 2026-11-23

### Added
- **Numbers in the sidebar:** proxy hosts (without drafts), users, valid devices and joined nodes, refreshed on every page change
  (`GET /api/counts`)

### Changed
- **Node overview as compact cards:** Caddy version, hosts with the share of public hosts, last contact, configuration state and the
  connection to the controller – address as seen by the agent and type of connection (internal, private, internet). “View config”,
  “Resync” and a menu for editing, details, new token and deleting. Below it, short instructions “Connect new node”. Agents from 1.14
  also report their controller address; migration 0023

## [1.13.0] – 2026-11-23

### Changed
- **“No access” page reworked:** reason as a label (“403 · device certificate”), a hint about the invitation and the certificate selection
  in the browser, plus service, own IP, time, processing time and request ID for questions. Light and dark mode according to the system
  setting
- **README in English** (the documentation under `docs/` stays in German)

## [1.12.0] – 2026-11-22

### Added
- **From internal networks without a certificate:** selectable per host with “Certificate only” (or protected paths) under Access.
  Devices in the LAN/VPN then get through without a client certificate, while the certificate requirement still applies from outside. The
  real connection IP is checked against the internal networks from Settings › Integrations. Because the IP is only known after the
  handshake, strangers without a certificate get “403 No access” instead of a handshake abort. Migration 0022

## [1.11.0] – 2026-11-22

### Changed
- **Origin map for all requests:** Statistics › Security now shows where requests come from overall, with the filters “All”, “Denied”
  (orange) and “Accepted” (green). Requests without a country (private or local addresses) are counted below. Also works with Loki and
  VictoriaLogs (`GET /api/stats/countries?which=all|denied|allowed`)

## [1.10.0] – 2026-11-21

### Added
- **Node interface and admin networks:** `TESSERACT_AGENT_API_PUBLIC` (default `true`) exempts the interface for the nodes
  (`/api/agent/…`, installation script) from `TESSERACT_ADMIN_NETWORKS` – the web interface stays limited to the home network, while nodes
  report in from anywhere. `false` also limits the nodes. Shown under Settings › General
- **DNS record for the Tesseract domain:** Settings › Integrations › DNS records creates a CNAME or A/AAAA for `TESSERACT_DOMAIN` at
  Cloudflare (never via the proxy) so that nodes outside the home network find the controller; updated on start
- New public IPs of a node also update the A/AAAA records of its hosts (and, for the local node, those of the Tesseract domain)

## [1.9.0] – 2026-11-21

### Added
- **DNS record at Cloudflare automatically:** selectable when creating or editing a host. The default per domain (Settings › Integrations ›
  DNS records): CNAME to a name (e.g. the DDNS name) or A/AAAA to the node's public IPs or your own IPs, optionally via the Cloudflare proxy;
  can be changed per host. The record is created before applying to Caddy, and changed and deleted with the host. Other records are left
  alone, and errors are shown at the host. The preliminary check shows what will be created
- Migration 0021 (DNS fields on the host)

## [1.8.1] – 2026-11-20

### Fixed
- Overview › Recent events: for older entries, the date ran into the title. Now short as “19.11. 22:52” (year only if it is not the current
  one) in a wider column

## [1.8.0] – 2026-11-20

### Added
- **Automatic GeoIP database:** with `TESSERACT_GEOIP_AUTO=dbip`, the controller downloads “IP to Country Lite” from DB-IP (no account),
  checks the file, renews it monthly and uses it without a restart. Status and “Update now” under Settings › Metrics, attribution below the
  map. Off by default (the only outgoing connection). If a DNS filter such as Pi-hole or AdGuard blocks the domain, the error message says so

## [1.7.0] – 2026-11-20

### Added
- **Web interface only from certain networks:** `TESSERACT_ADMIN_NETWORKS` in `.env` (comma-separated, default `0.0.0.0/0,::/0` = all
  networks). From other networks, Caddy drops the connection without an answer – including the HTTP redirect. Invitations, device renewal,
  the agent interface, `/metrics` and `/install` stay reachable everywhere. The real connection IP is checked. Shown under Settings › General ›
  Access to the interface

## [1.6.0] – 2026-11-20

### Added
- **Hosts from Docker labels:** containers with `tesseract.domain` become proxy hosts (port, target, access, internal networks, grants, WAF,
  challenge type by label). Locally the controller reads via `TESSERACT_DOCKER_HOST` (socket proxy in the Compose profile `docker`), agents
  report their containers with `TESSERACT_AGENT_DOCKER_HOST`. New hosts are drafts, grants only to existing groups/people, stopped containers
  disable their host. Settings › Integrations › Docker labels
- **Log view and statistics from Loki or VictoriaLogs:** if you want (Settings › Metrics or `TESSERACT_LOGS_EXTERNAL`) instead of from SQLite –
  as far back as the log store keeps data
- **Restic as a backup target:** repository (REST, S3, B2, SFTP, directory) with password and optional credentials; the repository is created if
  needed, cleaned up via `restic forget --prune`. restic is included in the controller image

### Upgrade
- Migration 0020 (source of the hosts). Take over `compose.yaml` if you want to use the socket proxy (profile `docker`)

## [1.5.0] – 2026-11-19

### Added
- **Light mode:** follows the system setting, switch in the sidebar (system → light → dark), remembered per browser
- **Favicon** for browser tabs and bookmarks
- **Turn hosts on and off in the list:** switch directly in the row, new filter “Disabled”, disabled hosts dimmed

### Changed
- **Editing a host is a separate page** instead of the narrow side panel next to the list: tabs General · Access · Security · History, active
  switch in the header, preliminary checks as when creating, and the save bar stays visible when scrolling. If there are unsaved changes,
  switching tabs asks first

## [1.4.2] – 2026-11-19

### Added
- **Cloudflare token via `.env`** (`TESSERACT_CLOUDFLARE_TOKEN` or `…_FILE`): applies on every start and is locked in the web interface
- **Certificate of the web interface via DNS-01:** if a Cloudflare token is stored, the web interface also gets its certificate via DNS –
  without port forwarding and without a public DNS record (e.g. `tesseract.home.beispiel.de` only in the local DNS). If it is below a shared
  wildcard certificate, it uses that
- Caddy uses the token already on the very first start (`Caddyfile.cloudflare`), before the controller applies its config

### Upgrade
- The Caddy container now starts with `command: tesseract-caddy` and is passed `TESSERACT_CLOUDFLARE_TOKEN` – take over `compose.yaml`. With the
  old `compose.yaml` everything keeps running, only the very first start then does not use DNS-01

## [1.4.1] – 2026-11-19

### Fixed
- **Public IPs per node:** previously there was only one list for all nodes, so the DNS check when creating a host compared hosts on other nodes
  with the controller's IP too. The IPs now belong to the node (Nodes › Edit), and the check uses those of the selected node. The local node
  takes over a previously entered list (migration 0019)
- Nodes can be edited in the web interface (name, location, public IPs)

## [1.4.0] – 2026-11-19

### New
- **Import an existing CA:** root certificate with root key (Tesseract creates the intermediate certificate and forgets the root key) or with a
  finished intermediate certificate and its key. ECDSA or RSA (from 2048 bits)
- **Switch the root CA:** newly created or imported. The old intermediate certificate stays trusted as long as devices or nodes depend on it;
  agents then renew their certificate by themselves (`renew_cert` in the reply to the status)
- **VictoriaLogs** as a log store besides Loki (`TESSERACT_LOKI_KIND=victorialogs`, Compose profile `victorialogs`)
- **Node without the controller:** the agent keeps the last loaded config and loads it again if Caddy comes up without a config after a restart –
  even without the controller

### Fixed
- After switching the intermediate certificate, the old one was only trusted as long as devices depended on it – nodes were not counted and could
  lose contact with the controller

## [1.3.1] – 2026-11-19

### New
- **Permanent IP ban:** IPs can now also be banned forever (until unblocked by hand); additionally 90 days and 1 year as durations. Database
  migration 0018

## [1.3.0] – 2026-11-19

### New
- **SSO for the admin interface** via OpenID Connect (Authelia, Keycloak, Authentik, Dex …): authorization code with PKCE, ID token verified via
  JWKS, admin by group or email. The admin device certificate remains the first hurdle. Tested with Dex and groups from LDAP
- **Passkeys (WebAuthn)** for admins – sign in without a password; several per account
- **Password sign-in can be turned off** once SSO or a passkey is set up; emergency exit `tesseract admin password-login on`
- **LDAP sync** for people and groups (OpenLDAP, Active Directory, FreeIPA …): regularly or by hand, with preview; disabled or removed people are
  blocked including their devices; protection against misconfiguration. Tested against OpenLDAP
- Guide: [docs/en/anmeldung.md](docs/en/anmeldung.md)

### Upgrade
- The database migration runs automatically. New dependencies: `webauthn`, `ldap3`, `pyjwt`.

## [1.2.0] – 2026-11-19

### New
- **Loki as an additional log store**: access and WAF logs of all nodes also go to Loki (Settings › Metrics, connection test, buffer during
  outages). Loki is optional in the Compose stack: `docker compose --profile loki up -d`, `TESSERACT_LOKI_URL=http://loki:3100`
- **Git mirror of the configs** (Settings › Backup): hosts, Caddy configs, IP lists and settings in readable form in a Git repository, every change a
  commit. Sign in by token or SSH deploy key; without secrets and people. The image contains `git` and `ssh` for this
- **Guests renew their device themselves** via `https://<controller>/v` – open it on the device, and the still valid certificate is the proof. From 30
  days before expiry (adjustable), immediately after a CA switch. Can be turned off under Settings › Certificate authority; the link is shown on the
  invitation page after registration

### Upgrade
- Update the controller. The config is applied again on start (public paths `/v` and `/api/renew` for self-renewal). Agents do not need an update.
- Loki is optional: `docker compose --profile loki up -d` and set `TESSERACT_LOKI_URL`.

## [1.1.0] – 2026-11-18

### New
- **Install nodes with a one-liner**: `curl -fsSL https://<controller>/install/node.sh | sudo sh -s -- --token …` sets up Caddy and the agent and shows
  the fingerprint; `--update`, `--uninstall`, `--install-docker`, `--registry-token`; for an internal domain with a checksum and the CA included; uses
  preloaded images if the registry is missing
- **https to the target without certificate verification** per host – for self-signed certificates (Proxmox, Unifi, NAS interfaces)
- **Missing Caddy modules** are detected when saving: a host with WAF or DNS-01 on a node without the module is rejected with a clear message instead of
  Caddy later discarding the whole config
- **Reachability of the target from the node**: for agent nodes, the agent itself checks (agent ≥ 1.1), no longer the controller
- **Certificate overview for all nodes**: agents read the certificates of their Caddy
- Tasks for agents over the existing long polling (no inbound connection needed)

### Fixed
- Locally built images contained an existing `backend/.env` (development values, e.g. without background tasks). The images published via GitHub were not
  affected. If you build yourself: `docker compose up -d --build`
- After setting up the CA, Caddy only asked for client certificates after the next change – agents and admin devices were not recognised until then
- For agent nodes, the certificate overview queried the controller machine instead of the node

### Upgrade
- Update the controller and agents; older agents keep working, only the check from the node and the node's certificates need agent 1.1.

## [1.0.0] – 2026-11-18

First stable version (phases 0–6 of the [roadmap](docs/roadmap.md), German).

### Proxy & certificates
- Proxy hosts with a wizard, preliminary checks, versioning with diff and restore
- Let's Encrypt via HTTP-01 and DNS-01 (Cloudflare), shared wildcard certificates, custom certificates, certificate overview

### Access
- Own CA, one client certificate per device, mTLS instead of a VPN, access per path and area
- People, groups, access matrix, invitations with confirmation code and admin approval
- Access type “Internal networks only”, web interface only with an admin certificate
- CA switch with a transition, renewing devices, expiry reminders

### Security
- Coraza WAF (OWASP CRS) per host and area, IP filter, IP lists, auto-ban, Authelia as middleware
- Rate limits, security headers, strict CSP, hardened containers, no external requests from the web interface

### Multi-node
- Agent for further nodes: joining by token, outbound mTLS (also behind NAT), config distribution, overwrite/adopt drift, module detection, automatic
  renewal of the node certificate

### Observability
- Central logs of all nodes with search and actions, statistics with an origin map, tamper-evident audit log with a checksum chain, Prometheus metrics,
  Grafana dashboard, notifications via ntfy, email, webhook

### Operations
- Encrypted backups (local, S3) with a schedule, test and restore
- Settings and admin password via `.env`
- Published images for amd64 and arm64
