# Security

[Deutsch](../security.md) · **English**

Based on the security review for version 1.0 and extended since. Complements the
[security model](architecture.md#security-model).

## Attack surface

| Surface | Reachable by | Protection |
|---|---|---|
| Hosts (ports 80/443 of the nodes) | internet or internal network | IP filter, mTLS, Coraza WAF, Authelia, host sign-in – per host |
| Web interface + API (controller domain) | anyone who can reach the domain | password (Argon2), session cookie `HttpOnly`/`Secure`/`SameSite=Strict`, optionally only with an admin device certificate |
| Invitation page `/e/…`, `/api/enroll/*` | public | token (stored only as SHA-256), separate confirmation code, admin approval, throttling per IP, rate limit |
| Self-renewal `/v`, `/api/renew` | public | the valid, non-revoked device certificate is the proof (verified by Caddy, fingerprint via header); only in the period before expiry; can be turned off; rate limit 30/min |
| Setup link `/a/…`, `/api/account/*` | public | token (only SHA-256, 7 days, one per person), origin check, throttling per link, TOTP secret encrypted |
| Host sign-in `/h/…`, `/api/hostauth/*` | public | password per host (argon2), throttling per IP/host + auto-ban, origin check, one-time code bound to a state cookie, cookie only for the host domain, redirects only to paths of the host – see [host-anmeldung.md](host-anmeldung.md) |
| `/api/agent/*` | public | joining: single-use token (30 min) + confirmation with key fingerprint; afterwards node certificate **and** agent token |
| `/metrics` | public if turned on | bearer token, admin certificate or IP list |
| Caddy admin API | internal Docker network only | never published |
| Controller port 8000 | internal Docker network only | never publish – see “Trust in Caddy” |

## Measures

- **Rate limits per IP** (in addition to blocks after failed attempts): sign-in 20/min, invitation page
  and `/api/enroll/*` 60/min, agents joining 30/min, `/metrics` 120/min. Response `429` with
  `Retry-After`.
- **Real client IP behind Caddy:** the controller only accepts `X-Forwarded-For` from private networks
  (`TESSERACT_FORWARDED_ALLOW_IPS`). Before that it only saw Caddy's IP – the sign-in throttling would
  have locked everyone out after five failed attempts, and the audit log showed the wrong address.
- **Security headers** on every response (`nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`,
  `Permissions-Policy`, `Cross-Origin-Opener-Policy`); HTML additionally with a strict content security
  policy (`script-src 'self'`, `frame-ancestors 'none'` …).
- **No external requests from the web interface:** fonts and map data are part of the build. The admins'
  IP addresses go to nobody.
- **Hardened containers:** controller and agent with a read-only file system (`read_only`, data only in
  the volume), `no-new-privileges`, all Linux capabilities removed; Caddy only keeps `NET_BIND_SERVICE`.
  All images run as a non-root user (except Caddy, which opens ports 80/443).
- **Dependencies** are checked for known vulnerabilities by the CI on every push (`pip-audit`,
  `npm audit`).

## Secrets

| What | Where | How |
|---|---|---|
| Root key of the CA | offline with the admin | never on the controller, only decrypted briefly during a CA switch |
| Key of the intermediate certificate, Cloudflare/ntfy/S3 tokens, SMTP password, backup passphrase | database | AES-256-GCM with the master key (`secret.key` or `TESSERACT_SECRET_KEY`) |
| Admin password | database | Argon2id |
| Session, invitation, agent and metrics tokens | database | only SHA-256 |
| Backups | target (local, S3, Restic) | AES-256-GCM, key derived from the passphrase with scrypt, authenticated header |
| Git mirror | Git repository | **unencrypted**, but without secrets and people; token/SSH key encrypted in the database, passed to `git` only via the environment or a short-lived file (0600) |
| Keys of the devices (`.p12` + password) | database if “Keep certificates” is on (default) | AES-256-GCM with the master key; retrievable only when signed in and recorded in the audit log, download link 15 min/3 downloads without password; revoked = deleted. Turned off: delivered once, never stored |
| Client certificate of the controller | database + `<data>/controller-client/` (0600) | key in the database encrypted with the master key |

## Trust in Caddy (deliberate)

The controller trusts two pieces of information from Caddy: the fingerprint of the client certificate
(`X-Tesseract-Client-Fingerprint`) and the client IP (`X-Forwarded-For`). Caddy overwrites both headers on
every request. Anyone who can reach the controller port **directly** could forge them – that is why port
8000 stays in the internal Docker network (as in `compose.yaml`). Since 1.24, signing people in by device
certificate also depends on this ([anmeldung.md](anmeldung.md#people-by-device-certificate)) – all the more
reason why the port must not be reachable from outside.

## Known limitations

- Server-side requests to addresses entered by the admin (reachability of the target, integration checks,
  webhook, S3, ntfy) are intended and only possible for signed-in admins.
- Rejected TLS handshakes (strict mTLS) do not appear in the logs.
- If a host asks for client certificates, TLS session resumption (session tickets) is off: otherwise a
  session started without a certificate would continue without one, and a newly installed device
  certificate would not get through. Every new connection therefore performs a full handshake; after the
  “No access” page, Caddy closes the connection.
- For the same reason HTTP/3 is then off: browsers do not send client certificates over QUIC. In that case
  Caddy only speaks HTTP/1.1 and HTTP/2 – for all hosts of this node.
- As soon as a host uses client certificates, Caddy strictly checks that SNI and host header match
  (`strict_sni_host`); otherwise mTLS could be bypassed via the connection of an open host. With wildcard
  certificates, however, browsers reuse connections of other hosts and then get 421 (Misdirected Request).
  This is deliberate; the web interface repeats such requests itself. With other services behind Tesseract
  a 421 page may appear occasionally – reloading helps.
- Admin sign-in by password, passkey or SSO (OIDC) – see [anmeldung.md](anmeldung.md). Password sign-in can
  be turned off.

## Reporting vulnerabilities

Please do not open a public issue. Use “Report a vulnerability” (GitHub Security Advisories) in the
repository instead.
