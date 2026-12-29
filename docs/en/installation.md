# Installation

[Deutsch](../installation.md) · **English**

Tesseract runs as two containers: the **controller** (web interface, API, database) and
**Caddy** (reverse proxy, certificates, WAF). Further servers join as nodes with an agent –
see [agent.md](agent.md).

## Requirements

- Linux server (amd64 or arm64, e.g. Raspberry Pi 4/5) with Docker and Docker Compose ≥ 2.24
- Ports **80** and **443** free and reachable from the internet (for Let's Encrypt via HTTP-01;
  with DNS-01 via Cloudflare, 443 is enough, and purely internal services need no open port)
- A DNS record for the web interface, e.g. `tesseract.example.com` → IP of the server
- About 300 MB of RAM and a few hundred MB of disk space (plus logs, depending on traffic)

## Step by step

```bash
mkdir tesseract && cd tesseract
curl -LO https://raw.githubusercontent.com/HiCubeBot/tesseract/main/compose.yaml
curl -L https://raw.githubusercontent.com/HiCubeBot/tesseract/main/.env.example -o .env
```

Edit `.env` – at least:

```ini
TESSERACT_DOMAIN=tesseract.example.com
TESSERACT_ADMIN_PASSWORD=a-long-password       # at least 12 characters
TESSERACT_ACME_EMAIL=admin@example.com
# a fixed version instead of "latest" is recommended, see
# https://github.com/HiCubeBot/tesseract/releases
TESSERACT_VERSION=<version>
```

Start it (the published images come from the GitHub Container Registry):

```bash
docker compose pull
docker compose up -d
docker compose logs -f tesseract
```

Prefer building yourself? Clone the repository and run `docker compose up -d --build`.

The web interface is then available at `https://<TESSERACT_DOMAIN>`.

### Where the certificate of the web interface comes from

The web interface only works over HTTPS and only under `TESSERACT_DOMAIN`. It does not work via
the server's IP address (the browser then sends no name, and Caddy aborts with
`SSL_ERROR_INTERNAL_ERROR_ALERT`).

| `TESSERACT_DOMAIN` | Certificate | Requirement |
|---|---|---|
| public domain (`tesseract.example.com`) | Let's Encrypt via HTTP-01 | public DNS record pointing to the server, port 80 reachable from outside |
| public domain + `TESSERACT_CLOUDFLARE_TOKEN` | Let's Encrypt via DNS-01 | only the token (permissions “Zone › Zone › Read” and “Zone › DNS › Edit”) – the name may exist only in your home network, e.g. `tesseract.home.example.com` in your local DNS |
| internal name (`.lan`, `.home.arpa`, `.local`) | Caddy's own CA | none; the browser warns until Caddy's root certificate is imported |

Only the ending decides whether a name is “internal”, not where your local DNS points.
For Let's Encrypt, `tesseract.home.example.com` is a public domain.

## First steps

1. Sign in with `admin` and the password from `.env`.
2. **Settings › Certificate authority**: create the CA. Store the **root key** and its passphrase
   offline (USB stick, password manager). You only need it for a later CA switch, and it is
   never stored on the server.
3. **Settings › Backup**: set a passphrase, a schedule (e.g. daily) and ideally a second target
   (S3). Run “Back up now” and “Test” once.
4. **Proxy hosts**: create your first host.
5. For private services: under **Users**, add yourself to the `Admin` group, issue a device and
   install the `.p12`. Then turn on **Settings › General › Access to the interface** – from then
   on, the web interface can only be reached with this device.
6. Optional: GeoIP database ([deployment.md](deployment.md#geoip-optional)), notifications
   (ntfy, email, webhook), Prometheus metrics.

## Further nodes

Create a node under **Nodes › Add node** and run the displayed command on the new server, e.g.:

```bash
curl -fsSL https://tesseract.example.com/install/node.sh | sudo sh -s -- --token <token>
```

Then compare the displayed fingerprint in the controller and confirm it. Options and special
cases (without Docker, private images, internal domain, no internet): [agent.md](agent.md).

**Images:** nodes pull `ghcr.io/hicubebot/tesseract-caddy` and `…/tesseract-agent`. If you host the
images in a private registry, pass `--registry-token` when installing.

## If something does not work

| Problem | Cause / solution |
|---|---|
| Certificate error in the browser | DNS does not point to the server yet, port 80 is closed, or `TESSERACT_ACME_EMAIL` is missing – `docker compose logs caddy` |
| Sign-in fails immediately with 429 | too many attempts – wait a few minutes |
| Web interface locked (admin device lost) | `docker compose exec tesseract tesseract admin mtls off` |
| Forgot the password | set a new one in `.env` and run `docker compose up -d` |
