# Operations

[Deutsch](../operations.md) · **English**

## Updating (upgrade path)

Tesseract follows [Semantic Versioning](https://semver.org/): within a major version (1.x),
updates need no manual work.

```bash
# 1. Back up first (web interface: Settings › Backup › Back up now) or:
docker compose exec tesseract tesseract backup create
# 2. Raise the version in .env (TESSERACT_VERSION=…) or keep "latest"
docker compose pull
docker compose up -d
```

- **Database migrations** run automatically on start. Going back to an older version is only
  possible with the backup made before. They run with foreign keys turned off (SQLite rebuilds
  tables in the process) and check all references afterwards. Up to 1.35.0 this lost grants,
  areas and versions of the hosts – see CHANGELOG 1.35.1.
- **Caddy** gets the complete config from the controller again right after the start.
- **Nodes:** update the controller first, then the nodes – under **Nodes** with “Update” if the
  updater is running ([agent.md](agent.md#updating-nodes-from-the-controller)), otherwise with the
  command shown there or `docker compose pull && docker compose up -d` on each node. The
  controller also understands older agents (from 0.1); new functions (e.g. logs from 0.2,
  automatic certificate renewal from 0.3) need the new agent.
- What changes with each version: [CHANGELOG.md](../../CHANGELOG.md) (German).

### Migrating `.env` after an update

New versions often add variables and comments to `.env.example`. `tesseract env migrate` rebuilds
your `.env` from the current template and keeps **all your own values** – exactly, including
quotation marks, `#` or spaces:

- Variables that are only commented out in the template are activated if you had set them.
- New variables are added with their default value or commented out.
- Variables that the template does not know (any more) go unchanged into a separate section for
  custom/outdated entries at the end.
- A backup is made first: `.env.bak-YYYYMMDD-HHMMSS`. Secrets never appear in plain text in the
  output.

The command is part of the controller image, together with the matching `.env.example` (from
version 1.27). Nothing needs to be installed – run the steps on the server exactly like this:

**1. Change to the folder** that contains `compose.yaml` and `.env`:

```bash
cd /opt/tesseract          # your folder – where you normally run "docker compose up -d"
```

**2. Get the new version** – depending on how you run Tesseract:

```bash
# ready-made images (quick start):
docker compose pull
# built from the repository:
git pull && docker compose build tesseract
```

**3. Dry run** – shows which values are kept, what is new and what is outdated. Writes nothing:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  tesseract tesseract env migrate /work/.env --dry-run
```

**4. Write** – creates the backup `.env.bak-…` first:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" -v "$PWD:/work" \
  tesseract tesseract env migrate /work/.env
```

**5. Start** with the new `.env`:

```bash
docker compose up -d
```

What the long command does – you do not need to change any of it:

| Part | Meaning |
|---|---|
| `docker compose run --rm` | starts a one-off container from the Tesseract image and deletes it afterwards |
| `--no-deps` | without Caddy and the others – the running stack is not touched |
| `--user "$(id -u):$(id -g)"` | runs as you, so that the new `.env` and the backup belong to you |
| `-v "$PWD:/work"` | your current folder (`$PWD`) is visible in the container as `/work`. `/work` is **not** a folder on the server, only the name inside the container – that is why your `.env` is called `/work/.env` there |
| `tesseract tesseract` | first the service from `compose.yaml`, then the command in the container |
| `env migrate /work/.env` | migrate the `.env`; `--dry-run` = only show |

Without Docker, directly in the repository (with [uv](https://docs.astral.sh/uv/) installed):

```bash
cd backend
uv run tesseract env migrate ../.env --dry-run   # dry run
uv run tesseract env migrate ../.env             # write
```

Use `--example PATH` for a different template. An image older than 1.27 does not know the command
yet – do step 2 first, then continue.

## Backup and restore

See **Settings › Backup**. In short:

- Backups contain the database (hosts, people, devices, grants, nodes, history, audit log) and
  the master key – encrypted with your passphrase. Access logs only if you want them.
- **Not** included: the root key of the CA (kept offline), Caddy's Let's Encrypt certificates
  (Caddy gets new ones), the nodes themselves (they get their config from the controller).
- Run a **restore test** every month (“Test” in the list) – it decrypts and checks the database
  without changing anything.

Moving the controller or recovering from a total loss:

```bash
# New server: compose.yaml + .env as for the installation, then
docker compose up -d tesseract && docker compose stop tesseract
docker compose cp tesseract-20261118-030000.tsbak tesseract:/data/restore.tsbak
docker compose run --rm -e TESSERACT_BACKUP_PASSPHRASE='…' tesseract \
  tesseract backup restore /data/restore.tsbak
docker compose up -d
```

Or in the web interface: **Backup › Restore from file**. The nodes then report back (their
certificates are part of the backup) and get the config.

If you use `TESSERACT_SECRET_KEY`, set the same value on the new server.

### Restic as a target

Under **Backup › Targets › Restic repository**, enter repository and password, save and click
“Check connection” – if the repository does not exist, the controller creates it. Every backup
becomes a snapshot with exactly one file (tag `tesseract`); old ones are removed with
`restic forget --keep-last N --prune` (N = “Keep”). Restic is included in the controller image.

| Repository | Example | Credentials (environment field) |
|---|---|---|
| REST server | `rest:https://nas:8000/tesseract` | user/password in the URL |
| S3 / MinIO | `s3:https://minio.example.com/backups/tesseract` | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` |
| Backblaze B2 | `b2:bucket:tesseract` | `B2_ACCOUNT_ID`, `B2_ACCOUNT_KEY` |
| SFTP | `sftp:backup@nas:/restic/tesseract` | SSH key in a volume, see below |
| Directory | `/data/restic` | – (does not protect against losing the server) |

The backup is already encrypted with the passphrase; Restic encrypts the repository as well.
Restic can hardly deduplicate encrypted files – the benefit is the many storage locations and the
retention. Restoring works as with the other targets (list › Restore) or by hand:

```bash
restic -r rest:https://nas:8000/tesseract snapshots --tag tesseract
restic -r rest:https://nas:8000/tesseract dump <id> /tesseract-20261120-030000.tsbak > restore.tsbak
```

SFTP needs an SSH key without a passphrase in the container (`/app/.ssh/id_ed25519` via a volume,
owner `tesseract`) and the server in `known_hosts`; the REST server is simpler.

### Git mirror

In addition to backups, the controller can write the config in readable form to a Git repository
(**Backup › Targets › Git mirror**). About 30 seconds after each change a commit is created; the
message lists the entries from the audit log (who changed what).

| File | Content |
|---|---|
| `hosts/<domain>.json` | settings per host, as in the history |
| `nodes/<name>.caddy.json` | Caddy config per node, keys redacted, without IP bans |
| `ip-lists.json`, `settings.json` | IP lists and settings without secrets |

Sign in with a **token** over HTTPS (GitHub, Gitea, GitLab: token with write access to the
repository) or an **SSH deploy key** (private key, e.g. `ssh-keygen -t ed25519`; add the public
key to the repository with write access). On first contact, the controller remembers the server's
host key (`/data/git-mirror-known_hosts`).

The mirror does not replace backups: people, devices and keys are missing. It is meant for
traceability and, in an emergency, for loading a Caddy config by hand. The repository should still
be private – it shows host names, internal targets and networks.

## Certificate authority

| What | When | How |
|---|---|---|
| Renew a device | reminder 30 and 7 days before | **Devices › Renew** – new `.p12`, grants stay; or guests do it themselves via `https://<controller>/v` (can be turned off) |
| Switch the intermediate certificate | reminder 90/30/7 days before (valid for 3 years) | **Settings › Certificate authority › Switch to a new intermediate certificate** with the root key; old devices keep working until they are renewed |
| Switch the root CA | the root expires (10 years), the root key is lost or compromised, or you move to an existing PKI | **Settings › Certificate authority › Switch of the root CA**: create a new one (new root key to store) or import one. Old devices keep working until they are renewed; nodes renew themselves. Install the new root certificate wherever the old one is trusted |
| Node certificate | valid for 2 years | the agent renews it itself from 60 days before |

## Monitoring

- **Overview** shows nodes, drift and join requests.
- **Notifications** report, among other things, offline nodes, failed transfers or backups, drift
  and expiring certificates.
- **Prometheus:** `/metrics` (Settings › Metrics), Grafana dashboards for download or ready-made
  in the Compose stack, see [Grafana](#grafana).
- **Loki or VictoriaLogs (optional):** for long retention of access and WAF logs, see below.
- **Audit log:** verification of the checksum chain at the top of the page.
- **Integrations:** Settings › Integrations shows whether the connected services are reachable.

### Logs in Loki

The log view and statistics use the controller's own database (retention: Settings › Metrics,
default 14 days). For longer retention or analysis in Grafana, the controller also sends every
entry to Loki.

```bash
# in .env
TESSERACT_LOKI_URL=http://loki:3100
TESSERACT_LOKI_KIND=loki
LOKI_RETENTION=2160h   # 90 days, optional

docker compose --profile loki up -d
```

If you already have a Loki, enter it under Settings › Metrics › Log store instead (optionally with
the tenant `X-Scope-OrgID`). If Loki is unreachable, the controller buffers up to 50,000 entries
in memory and sends them later.

Add Loki as a data source in Grafana (`http://loki:3100`; either attach Grafana to the stack's
`internal` network or publish port 3100 in `compose.yaml`). Examples:

```logql
{job="tesseract", reason="waf"} | json
sum by (host) (count_over_time({job="tesseract"} | json | status >= 500 [5m]))
{job="tesseract"} | json | ip="198.51.100.7"
```

### Logs in VictoriaLogs

VictoriaLogs works instead of Loki (less storage and RAM, its own query language LogsQL). The
controller sends the same entries via the JSON lines interface (`/insert/jsonline`); `job`,
`node`, `host` and `reason` are stream fields, all other values (`status`, `ip`, `country`,
`waf_rules` …) are individual fields.

```bash
# in .env
TESSERACT_LOKI_URL=http://victorialogs:9428
TESSERACT_LOKI_KIND=victorialogs
VICTORIALOGS_RETENTION=90d   # optional

docker compose --profile victorialogs up -d
```

Or choose “VictoriaLogs” under Settings › Metrics › Log store and enter the URL; the tenant is
`AccountID` or `AccountID:ProjectID`. In Grafana use the “VictoriaLogs” plugin, or query directly
in the built-in interface under `/select/vmui`. Examples:

```logsql
{job="tesseract", reason="waf"}
{job="tesseract"} status:>=500 | stats by (host) count()
{job="tesseract"} ip:="198.51.100.7"
```

### Grafana

Ready-made dashboards are in the repository under `docker/grafana/dashboards/` (their labels are
in German):

| File | Data source | Content |
|---|---|---|
| `tesseract-metriken.json` | Prometheus | nodes and versions, requests, denied by reason, response time p95, 5xx, WAF, data, paths (Sankey), certificate expiry |
| `tesseract-loki.json` | Loki | requests per host, denied by reason, response time p95, 5xx, paths (Sankey), WAF rules, countries, top IPs, network operators, denied requests as logs |
| `tesseract-victorialogs.json` | VictoriaLogs | like Loki, with LogsQL |

All dashboards select the data source via a variable (no hard-coded UIDs) and filter by **node**
and **host**. You can download exactly these files under Settings › Metrics (metrics at the top
right, Loki/VictoriaLogs next to the log store) – a test makes sure that download and repository
are identical.

**Paths of the requests (Sankey):** shows where requests come from, which host they go to and what
happens to them. The origin is “Zertifikat” (device with a client certificate), the name of the
first matching network from Settings › Integrations › Networks (e.g. “Home network”, “VPN”), “LAN”
for other private addresses, or “Internet”. The result is either let through or the reason for the
rejection (WAF, mTLS, IP, …). For this, the origin is stored as the field `origin` in every entry
for Loki/VictoriaLogs and as the label `origin` on `tesseract_requests_total`. The panel needs the
plugin `netsage-sankey-panel`.

**Grafana in the Compose stack** (profile `grafana`): data sources and dashboards are provisioned
(`docker/grafana/provisioning/`); the plugins for Sankey and VictoriaLogs are installed on start.

```bash
# in .env (optional)
GRAFANA_ADMIN_PASSWORD=…                    # otherwise admin/admin, Grafana asks for a new one
GRAFANA_PROMETHEUS_URL=http://prometheus:9090

docker compose --profile grafana --profile victorialogs up -d
```

The best way to make Grafana reachable is Tesseract itself: create a host with the target
`http://grafana:3000`, e.g. with “Certificate only”. Alternatively, publish the port in
`compose.yaml`. Prometheus is not part of the stack; the data source points to
`GRAFANA_PROMETHEUS_URL`. The dashboards in the “Tesseract” folder cannot be overwritten in
Grafana – save a copy for your own changes.

Your own Grafana: import the JSON files (Dashboards › New › Import) and install the plugins
`netsage-sankey-panel` and/or `victoriametrics-logs-datasource`.

### Log view and statistics from Loki/VictoriaLogs

Under **Settings › Metrics › Log store**, turn on “Read log view and statistics from …” (or set
`TESSERACT_LOGS_EXTERNAL=true`). Search, live view, details and statistics then query the log
store – as far back as it keeps data (Loki: `LOKI_RETENTION`, VictoriaLogs:
`VICTORIALOGS_RETENTION`). The controller's own database keeps collecting; it is needed for the
auto-ban, notifications and the devices' “last seen”.

- Search: the same syntax as usual, translated to LogQL or LogsQL. With VictoriaLogs, IP networks
  only work for IPv4 (`ip:198.51.100.0/24`).
- Loki limits a query to 30 days (`max_query_length`) – to go further back, use “Load older”.
- Key figures are aggregate queries (`sum by … count_over_time` or `| stats by …`); medians and
  p95 are calculated by the log store and may differ slightly from SQLite.
- Loki shows old logs that were imported all at once only after the ingester has written them
  (`query_ingesters_within`, default 3 hours); you will not notice this in normal operation.

## Maintenance mode

You can put a host (or several, selected in the host list) into maintenance: top of the host page
› **Maintenance …**. Visitors then get a maintenance page instead of the service, with status
`503`, `Retry-After` (end of the maintenance, otherwise 10 minutes) and `Cache-Control: no-store` –
search engines and monitors treat this as temporary.

- **When:** immediately or scheduled with a start and optional end. Without an end, the
  maintenance runs until someone ends it. The controller checks every 20 seconds whether a
  maintenance starts or ends and applies the configuration. **Agent nodes need the controller for
  this:** if it is unreachable at the scheduled time, the maintenance only starts or ends once it
  is running again.
- **Scope:** the whole host or only certain paths (e.g. `/admin/*`). Only maintenance of the whole
  host counts for the uptime monitor and status page.
- **Exceptions** still reach the service: devices with access to Tesseract (admin devices,
  default), the host's approved devices, internal networks, IP lists and paths without maintenance
  (e.g. `/api/health`). For the device exceptions, the host asks for a client certificate without
  requiring it – visitors without a certificate do not notice.
- **Maintenance page:** a template (Settings › Maintenance pages, three are included) or a custom
  page for the host. Either simple (title, Markdown text, logo, colour, light/dark, countdown, link
  to the status page) or your own HTML. Placeholders `{{host}}`, `{{ende}}` (end), `{{grund}}`
  (reason), `{{kontakt}}` (contact), `{{status}}`; in HTML also `{{countdown}}` and
  `{{datei:NAME}}` (file). With an English version, browsers that do not prefer German get the
  English page.
- **Security of the page:** logo and files are embedded as `data:` addresses (at most 1 MB in
  total). The page runs with a strict content security policy: no external content, no forms, only
  the built-in countdown script. The browser therefore does not run your own `<script>` blocks.
  The preview in the editor uses the same policy.
- **Uptime monitor:** does not check hosts in maintenance, reports no outage and closes an open
  incident without a notification. The public status page shows “Maintenance”, including planned
  maintenance with its period.
- **Notifications** “Maintenance started” and “Maintenance ended” exist, but are not assigned to
  any channel at first (Settings › Notifications).
- **Audit log:** planning, start, end, cancellation and changes to templates.

In logs and statistics, responses of the maintenance page have the reason “Maintenance”.

## Maintenance windows in the uptime monitor

For services that are regularly gone for a short time (e.g. Nextcloud shuts down every night for
its backup), there are **maintenance windows** per host: Host › General › Monitoring.

- **Recurring:** on selected weekdays (none selected = daily) from–to. If “to” is not later than
  “from”, the window ends the next day (23:30–01:00). The weekday is that of the start: “Sun
  23:30–01:00” applies in the night from Sunday to Monday.
- **Once:** date and time from–to, at most 31 days, e.g. for an update.
- **Note** (e.g. “Nextcloud backup”) appears in Operations, the host list and the host page.
- **Grace period:** the window stays valid for this many minutes after its end (0–120).

During the window, the monitor keeps checking. If the service is reachable, that counts normally.
If it is down, there is **no notification and no incident**, the state is “Maintenance” and the
check does not count against availability (Statistics › Operations, status page). **If the service
is still unreachable after the window and the grace period**, the monitor reports “Service
unreachable” after two failures, as usual. An outage that started before the window stays open.

**Time zone:** windows apply in the controller's local time: `TESSERACT_TIMEZONE` (e.g.
`Europe/Berlin`), otherwise `TZ`, otherwise UTC. The host page shows the time zone. When the clocks
change, the window keeps its local time (daily 00:00–00:45 stays 00:00–00:45). A window that spans
the change is one hour shorter or longer accordingly.

**Maintenance mode** (see above) also suppresses the notifications; it does not check the host at
all. There are no windows for the nodes' connection yet.

Like any host change, changes to the windows are recorded in the audit log and the host's history.

## Automatic DNS records (Cloudflare)

Under **Settings › Integrations › DNS records**, define per domain how new hosts are entered:

| Type | Value | Typical case |
|---|---|---|
| CNAME | a name, e.g. `home.example.com` | home network with DDNS: all hosts point to the DDNS name |
| A / AAAA | public IPs of the node (Nodes › Edit) or your own | server with a fixed IP; AAAA for IPv6 |

When creating or editing a host, choose “DNS record at Cloudflare › Create automatically”. Type,
target and proxy can be changed per host. Tesseract creates the record before it applies the config
to Caddy (so that Let's Encrypt finds the name), changes it with the host and deletes it with the
host. Drafts do not get a record yet.

- Only records created by Tesseract itself (comment “Tesseract: <domain>”) are changed or deleted.
  If the name already exists with a different value, Tesseract reports it and leaves it alone; if it
  already has the desired value, it is adopted.
- If something fails, the host is still saved; the error is shown at the host, and saving again
  retries.
- Neither client certificates (mTLS) nor “Internal networks only” work through the Cloudflare proxy
  (orange cloud) – Tesseract rejects the combination.
- The token needs “Zone › Zone › Read” and “Zone › DNS › Edit” – the same permissions as for DNS-01.
  “Check access” in the settings tests this.

### Record for the Tesseract domain (nodes)

Nodes outside your home network can only reach the controller if `TESSERACT_DOMAIN` resolves
publicly. Under **Settings › Integrations › DNS records › Tesseract domain for the nodes**,
Tesseract creates a CNAME for this (default: the domain's target, e.g. the DDNS name) or A/AAAA
(default: public IPs of the local node). Never through the Cloudflare proxy – the nodes sign in with
their own certificate. The record is updated on start and when the local node gets new IPs.

Together with `TESSERACT_ADMIN_NETWORKS` this means: the web interface is only reachable from your
home network, while nodes can still report in from anywhere (`TESSERACT_AGENT_API_PUBLIC=true`,
default). If the public IPs of a node change (Nodes › Edit), Tesseract also updates the A/AAAA
records of the hosts on it.

## Hosts from Docker labels

Containers with the label `tesseract.domain` become proxy hosts:

```yaml
services:
  navidrome:
    image: deluan/navidrome
    networks: [tesseract_internal]   # Caddy must be able to reach the container
    labels:
      tesseract.domain: "music.example.com"
      tesseract.port: "4533"          # not needed if there is exactly one port
      tesseract.access: "mtls"        # public | mtls
      tesseract.grants: "Family"      # existing groups/people
      tesseract.waf: "block"          # off | detect | block
```

More labels: `tesseract.scheme` (http/https), `tesseract.upstream` (target address, default is the
container name), `tesseract.internal` (true/false), `tesseract.tls` (http/dns), `tesseract.robots`
(off/allow/deny/deny-ai, robots.txt from Caddy), `tesseract.bot` (true/false, bot protection with
Anubis), `tesseract.enable` (false = skip).

Setup on the controller server:

```bash
# .env
TESSERACT_DOCKER_HOST=tcp://docker-proxy:2375
docker compose --profile docker up -d
```

The socket proxy only exposes the container list (read-only). Then turn it on under **Settings ›
Integrations › Docker labels**. On agent nodes, set `TESSERACT_AGENT_DOCKER_HOST` (ideally also to a
socket proxy); the agent reports the containers with every status.

Rules: new hosts are drafts until you apply them (or use “Apply new hosts right away”). If the
labels change, they win; you set all other fields in the web interface. Stopped or removed
containers disable their host, and a container that runs again enables it. Domains of manually
created hosts are not taken over.

## Emergency exits (only on the controller)

```bash
docker compose exec tesseract tesseract admin reset      # new random password
docker compose exec tesseract tesseract admin mtls off   # web interface without admin certificate
docker compose exec tesseract tesseract admin password-login on   # allow the password again (SSO down)
```

With `TESSERACT_ADMIN_PASSWORD` in `.env`, that password applies again on the next start.
