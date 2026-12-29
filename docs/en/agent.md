# Tesseract agent

[Deutsch](../agent.md) · **English**

The agent runs next to Caddy on every further node. It opens the connection to the controller
**itself and outbound** (HTTPS with a client certificate). That is why it works behind NAT and
needs neither an open admin port nor a VPN. The controller still talks directly to the local
Caddy in its own Compose stack (node `local`).

```
  Raspberry Pi (behind NAT)                      Controller
 ┌───────────────────────────┐  HTTPS + mTLS   ┌────────────────────────┐
 │ Caddy  ◄── admin API ──┐  │  outbound only  │ Caddy (controller      │
 │                        │  │ ──────────────► │ domain) → FastAPI      │
 │        Tesseract agent ┘  │                 │ /api/agent/*           │
 └───────────────────────────┘                 └────────────────────────┘
```

Package and image: `agent/` (Python 3.13, only `httpx` and `cryptography`).

## Adding a node

1. **Controller › Nodes › Add node** – name (e.g. `pi-parents`) and location. The controller
   shows a **join token** (valid for 30 minutes, single use) and a ready-made **installation
   command**. Requirement: the certificate authority is set up, because it signs the node
   certificates.
2. Run the command **on the new server** (Linux with Docker):
   ```bash
   curl -fsSL https://tesseract.example.com/install/node.sh | sudo sh -s -- --token <token>
   ```
   The controller's script creates `/opt/tesseract-node` (Compose file, `.env` with mode 600),
   pulls the images, starts Caddy and the agent, and shows the key fingerprint.

   | Option | Effect |
   |---|---|
   | `--install-docker` | install Docker via get.docker.com if it is missing |
   | `--registry-token T` (`--registry-user U`) | sign in to the registry if the images are not public (token with `read:packages`) |
   | `--dir PATH` | different folder instead of `/opt/tesseract-node` |
   | `--update` | bring an existing installation to the controller's version |
   | `--updater` / `--no-updater` | allow updates from the controller, or turn them off again ([below](#updating-nodes-from-the-controller)) |
   | `--uninstall --yes` | remove containers, volumes and folder |

   **Internal controller domain** (e.g. `tesseract.lan`, certificate from Caddy's own CA): the
   command then downloads the script with `-k`, but checks its **SHA-256 checksum** first. The
   script brings the CA along (from the controller's Caddy, `/pki/ca/local`), and the agent trusts
   only this controller with it.

   **No internet** on the node: load the images beforehand (`docker save … | ssh node docker load`);
   the script uses them if the registry is unreachable.

   You can still do it by hand with the template
   [`docker/node/compose.yaml`](../../docker/node/compose.yaml):
   ```bash
   cat > .env <<'END'
   TESSERACT_CONTROLLER=https://tesseract.example.com
   TESSERACT_JOIN_TOKEN=<token from the controller>
   END
   docker compose up -d
   docker compose logs agent
   ```
   The agent generates its own key (ECDSA P-256), sends a certificate signing request (CSR) and
   prints the **fingerprint of its key**.
3. **Confirm in the controller**: the request appears under Nodes (and in the overview) with host
   name and key fingerprint. Only confirm if the fingerprint matches the agent's output. The
   controller signs the CSR with the device intermediate certificate (CN `node:<name>`, EKU
   clientAuth, 2 years).
4. The agent fetches the certificate and agent token **exactly once** and from then on connects
   only via mTLS. After that you can assign hosts to the node under Proxy hosts.

Without Docker it works the same way on the command line:

```bash
cd agent && uv sync
uv run tesseract-agent join --controller https://tesseract.example.com --token <token>
uv run tesseract-agent run        # stay connected
uv run tesseract-agent status
```

If you need to set up the agent again (data lost, new machine): create a **New token** for the
node and join again. The old certificate becomes invalid once you confirm.

## What the agent does

| Task | How |
|---|---|
| **Config** | Long polling `GET /api/agent/config?known=<hash>&force=<n>&wait=25`. When something changes, the complete config arrives and the agent loads it into Caddy via `POST /load`. If Caddy rejects it, the old state keeps running and the error is reported; the same state is not tried again. |
| **Status** | Every 30 s and right after every load: loaded and **running** config (checksum), detected modules, agent and Caddy version. |
| **Drift** | If the running config differs from the loaded one (someone changed Caddy directly), the agent sends it along (Base64 JSON). The controller shows the differences per host. |
| **Logs** | New lines from Caddy's access and WAF log first go into a buffer on disk (`/data/waf-buffer.jsonl`, at most 200,000 lines, the oldest are dropped first) and are delivered via `POST /api/agent/logs`. They appear in logs and statistics; WAF hits count towards the auto-ban like those of the local Caddy. |
| **Metrics** | If the controller asks for it in its reply to the status, the agent also sends the `caddy_*` metrics of its Caddy. |
| **Tasks** (from 1.1) | With long polling (`tasks=1`) the agent also picks up tasks: whether a target is reachable from the node (TCP), which certificates its Caddy serves for certain names, preview images (1.45) and whether integrations are reachable (1.49). Results go to `POST /api/agent/tasks/{id}`. Note: the agent runs in its own container – `127.0.0.1` there means the agent, not Caddy. |
| **Modules** | Via Caddy's `/adapt` (nothing is loaded): `http.handlers.waf` (Coraza) and `dns.providers.cloudflare`. If a module is missing, the Nodes page warns. |

If the controller is unreachable, Caddy keeps running with the last loaded state (`--resume`),
and the agent retries with growing pauses (up to 60 s). After 90 s without contact, the
controller shows the node as **offline**.

**Restart without the controller (from 1.4):** when Caddy restarts, it loads its saved state via
`--resume` (volume `caddy-config`). If that is missing – volume recreated, Caddy started without
`--resume` – Caddy comes up with only the admin API. The agent checks every 10 s whether Caddy is
running without a config and then loads its own copy of the last loaded state
(`/data/last-config.json`, readable only by the agent) without asking the controller. The agent
does not touch a config that was changed on purpose and is not empty (that is drift, see below).

**CA switch (from 1.4):** if the node certificate no longer comes from the active intermediate
certificate, the controller says so in its reply to the status (`renew_cert`), and the agent
renews its certificate immediately instead of 60 days before expiry.

## Drift: overwrite or adopt

- **Overwrite with controller**: the controller increments `force`, and the agent reloads the
  controller's state even if nothing changed there.
- **Adopt change**: the running config is considered fine and no longer reported as drift. It only
  stays until the controller applies the next change to this node. It is **not** copied into the
  controller's hosts; permanent changes belong in the controller.

For the local node, the controller itself checks the running config every 30 seconds.

## Security

- The agent authenticates twice: with the **node certificate** (Caddy on the controller domain
  verifies it against the intermediate certificate and passes on the fingerprint) **and** with the
  **agent token** (`Authorization: Bearer …`, stored in the controller only as SHA-256).
- `/api/agent/*` stays reachable without an admin certificate even if the web interface requires
  one; the controller does the check itself. Joining and fetching are rate-limited per IP, like
  the invitation page.
- Node certificates are on no access list and therefore open no hosts.
- Caddy's admin API stays in the node's internal Docker network and is never published.
- The config contains secrets (e.g. the Cloudflare token for DNS-01) in plain text, because Caddy
  needs them that way. It is only sent over the mTLS connection.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `TESSERACT_AGENT_CONTROLLER` | – | address of the controller, e.g. `https://tesseract.example.com` (only for joining) |
| `TESSERACT_AGENT_JOIN_TOKEN` | – | join token; has no effect after joining |
| `TESSERACT_AGENT_DATA_DIR` | `data` (image: `/data`) | key, certificate, state, log buffer |
| `TESSERACT_AGENT_CADDY_ADMIN_URL` | `http://caddy:2019` | admin API of the Caddy on this node |
| `TESSERACT_AGENT_CADDY_ADMIN_LISTEN` | `0.0.0.0:2019` | admin address in the generated config; must match the admin URL |
| `TESSERACT_AGENT_ACCESS_LOG` | – | Caddy's access log (shared volume) |
| `TESSERACT_AGENT_WAF_LOG` | – | Caddy's WAF log (shared volume) |
| `TESSERACT_AGENT_CONTROLLER_CA` | – | CA file if the controller's certificate is not publicly trusted (e.g. Caddy's local CA for `tesseract.lan`) |
| `TESSERACT_AGENT_CADDY_TLS_ADDRESS` | host of the admin URL, port 443 | HTTPS port of Caddy for the certificate overview |
| `TESSERACT_AGENT_DOCKER_HOST` | – | Docker API for hosts from container labels, e.g. `tcp://docker-proxy:2375` (socket proxy, read-only) or `unix:///var/run/docker.sock`. Empty = report no containers |
| `TESSERACT_AGENT_PREVIEW_URL` | – | Gotenberg on this node for preview images (already set in the template) |
| `TESSERACT_AGENT_CADDY_BIN` | `caddy` | Caddy binary for the version display. Usually not present with Docker; the controller then shows “–” |
| `TESSERACT_AGENT_LOG_LEVEL` | `info` | log level |

## Interface

| Method & path | Authentication | Purpose |
|---|---|---|
| `GET /install/node.sh` | – | installation script (without secrets; the token is passed as an argument) |
| `POST /api/agent/join` | join token | CSR, host name, version → `node_id`, fetch secret |
| `GET /api/agent/join/{node_id}` | `X-Join-Secret` | `202` waiting · `200` certificate, chain, agent token (once) · `403` rejected |
| `GET /api/agent/config` | certificate + token | desired config (long polling, `204` if unchanged) |
| `POST /api/agent/status` | certificate + token | status, running config in case of drift |
| `POST /api/agent/tasks/{id}` | certificate + token | result of a task (from 1.1) |
| `POST /api/agent/renew` | certificate + token | renew the node certificate (from 1.0) |
| `POST /api/agent/logs` | certificate + token | buffered access and WAF log lines |
| `POST /api/agent/waf` | certificate + token | WAF lines only (agent 0.1) |

## Development

```bash
cd agent
uv sync
uv run pytest && uv run ruff check . && uv run ruff format --check .
docker build -t tesseract-agent:dev agent/     # from the repository root
```

## Updating nodes from the controller

If an agent runs an older version than the controller, **Nodes** shows that an update is
available. After three days, the notification “Node outdated” is sent once.

**With the updater** (recommended if you do not maintain the nodes by hand):

```bash
curl -fsSL https://tesseract.example.com/install/node.sh | sudo sh -s -- --update --updater
```

This enables the Compose profile `updater` (`COMPOSE_PROFILES` and `TESSERACT_NODE_DIR` in
`.env`). The node's card then has an **Update** button, and the top of the page has **Update all**.

Procedure:

1. The controller sets the target version (its own). Only **one node at a time** is updated; the
   others wait.
2. The agent receives the version in the reply to its status message and puts it into the shared
   volume `agent-update`. The agent itself has **no** access to Docker.
3. The `updater` service (image `docker:cli`, no network, no capabilities) checks the format of
   the version, writes it to `.env` as `TESSERACT_VERSION`, pulls the images and restarts Caddy
   and the agent.
4. If the new agent does not report back within 3 minutes, the updater **restores the old
   version**. The controller then marks the node as failed and pauses the update of the remaining
   nodes. If there is no response after 10 minutes, the update also counts as failed.

Start, success and errors are recorded in the audit log and trigger notifications (“Node
updated”, “Node update failed”).

> **Security:** the updater mounts the Docker socket and thus effectively has root rights on the
> node. It only accepts a version number (`1.2.3`) from a file, has no network and only restarts
> `caddy` and `agent`. If you do not want that, leave the profile off and update by hand: Nodes
> then shows the matching command (`… node.sh | sudo sh -s -- --update`).

Adjustable in the node's `.env`: `TESSERACT_UPDATE_TRIES` (attempts of `TESSERACT_UPDATE_PAUSE`
seconds each, default 36 × 5), `UPDATER_DOCKER_VERSION` (default `28-cli`).
