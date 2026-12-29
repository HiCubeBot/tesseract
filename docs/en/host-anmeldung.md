# Host sign-in by Tesseract

[Deutsch](../host-anmeldung.md) · **English**

You can protect a host with a built-in sign-in – without Authelia and without a device certificate. It
is meant, for example, for a page you quickly want to share with someone. Setting: Host › Security ›
**Host sign-in**.

| Method | Belongs to | From version |
|---|---|---|
| Shared password | the host – only valid for this host | 1.32 |
| TOTP (authenticator app) | the person – valid for all hosts | 1.33 |
| Passkey / hardware token (WebAuthn) | the person – valid for all hosts | 1.34 |

Selectable per host: **Require shared password** (on/off) and **Factor of the person** – none, TOTP,
passkey/hardware token or “TOTP or passkey”. At least one of the two must be set. Examples:

| Password | Factor | Result |
|---|---|---|
| on | none | shared password (for sharing) |
| on | TOTP | password + the person's code |
| on | passkey | password + token as a second factor |
| off | passkey | passwordless with a passkey/token |
| off | TOTP | code only (not recommended) |

With a factor, the people who have been granted access to the host may sign in (Host › Access,
directly or via a group). With TOTP they use their name or email plus a code; with a passkey no name is
needed (the browser offers the matching keys).

## Passkeys and hardware tokens

- Set up with the same setup link as TOTP: **Add security key** (YubiKey, Nitrokey, SoloKey – USB/NFC)
  or **Passkey on this device** (fingerprint, face, PIN). Several per person (e.g. main and spare
  token), at most 10.
- Remove: on the setup page, or by the admin under Users › person. This ends the person's sign-ins with
  a passkey.
- **Hardware tokens only** (per host): only device-bound keys count. They are recognised by the WebAuthn
  flag “backup eligible”: synced passkeys (iCloud Keychain, Google Password Manager, 1Password …) set
  it, security keys do not. There is deliberately no attestation check or list of allowed vendors –
  browsers often do not reveal the vendor identifier (AAGUID); it is stored if available.
- User verification (PIN/biometrics) on the key is mandatory, and the signature counter is tracked.

### Relying party ID

WebAuthn binds a key to a domain (RP ID). The sign-in page always runs under the controller domain
(`/h/<id>`), so the RP ID is `TESSERACT_DOMAIN` – just like for the admins' passkeys. One passkey
therefore works for **all** hosts, even under completely different domains (`photos.example.org`,
`nas.other-domain.com`): when signing in, the browser only talks to the controller domain, and the host
only receives the one-time code afterwards. A sign-in page under the host domain
(`/.tesseract/login`) is therefore not needed.

Consequences: after moving to a different `TESSERACT_DOMAIN`, all passkeys must be created again. Admin
and personal passkeys are in separate tables; the same key cannot be in both. Passkeys do not work
without HTTPS (except on `localhost`).

## Setting up TOTP

1. Users › person › **Setup link** creates a link `https://<TESSERACT_DOMAIN>/a/…` (valid for 7 days,
   with a QR code). A new link invalidates the old one.
2. The person opens the link, scans the QR code with their app (Aegis, 2FAS, Google Authenticator …)
   and confirms with a code.
3. The page then shows **10 recovery codes** once (to save as a file). With the link, the person can
   create new codes (with a current code) or set up a new phone.

Resetting (phone lost): Users › person › TOTP › **Reset** – ends the person's sign-ins with TOTP. Then
send a new setup link.

**Remember device:** anyone who has used TOTP or a passkey once is known as that person on this device
for 12 hours (30 days with “Remember this device for 30 days”). Further hosts with the same factor then
do not ask again (“Continue as …”) – but a shared password is still asked for, because it only applies to
its host. A passkey does not replace TOTP and vice versa; a synced passkey is not enough for hosts that
only accept hardware tokens. “Not you? Sign out” on the sign-in page ends this.

The service receives the signed-in person in the headers `Remote-User` (name) and `Remote-Email`. Caddy
first deletes headers of the same name sent by the client.

## Flow

```
Browser ──► Caddy (host) ── forward_auth ──► Controller  /api/hostauth/<id>/verify
   │            │                                 │ 204 = signed in → on to the service
   │            │◄──── 302 + state cookie ────────┘ otherwise redirect to the sign-in page
   ▼
https://<TESSERACT_DOMAIN>/h/<id>   sign-in page (public path)
   │  POST /api/hostauth/<id>/login  → one-time code (60 s)
   ▼
https://<host>/.tesseract/auth/callback?code=…   Caddy → controller: set cookie, go back
```

1. On every request Caddy asks the controller via `forward_auth` and sends the cookies of the host
   domain along. The local node goes directly to the controller (`TESSERACT_CONTROLLER_UPSTREAM`),
   agent nodes via `https://<TESSERACT_DOMAIN>`.
2. Without a valid sign-in, Tesseract redirects to the sign-in page under the controller domain. Images,
   scripts and APIs (no `Accept: text/html`, not GET/HEAD) get `401` instead of a redirect.
3. After signing in, a one-time code leads back to the host. The controller exchanges it under
   `/.tesseract/auth/callback` for the session cookie and redirects to the original page.

The sign-in page and `/api/hostauth/*` are always public on the controller domain – even with
`TESSERACT_ADMIN_NETWORKS` and “Admin certificate only”. The controller domain must therefore be
reachable from wherever the host's users come from.

Sign out: `https://<host>/.tesseract/auth/logout`.

## Security

- **Password:** stored only as an argon2 hash, never returned, not in the history (which only shows when
  it was changed). At least 8 characters; “Generate” suggests 16. A new password or turning the sign-in
  off ends all sign-ins at the host.
- **Cookies:** `__Host-tesseract-auth` – only for exactly this host domain (no subdomains), `Secure`,
  `HttpOnly`, `SameSite=Lax`, adjustable lifetime (1 hour to 30 days). Only the SHA-256 of the token is
  stored. The host is therefore only reachable over HTTPS (port 80 redirects).
- **Login CSRF:** before jumping to the sign-in page, the host sets a state cookie
  (`__Host-tesseract-state`, 15 minutes). The one-time code is only valid together with this cookie –
  nobody can be tricked into using someone else's code.
- **CSRF when signing in:** `POST /login` only with JSON and the `Origin` (or `Referer`) of the controller
  domain.
- **No open redirect:** it only goes back to a path (`/…`, never `//…`) under the host's name from the
  database. For wildcard hosts, the name must match the wildcard.
- **Throttling:** 5 failed attempts per IP (IPv6 as /64) and host in 15 minutes, then `429`. In addition,
  30 sign-in attempts per minute and IP. Failed attempts count towards the **auto-ban** (same threshold
  as WAF hits).
- **Audit log:** `host_login`, `host_login_failed`, `host_logout` with host and IP – for TOTP with the
  person, for recovery codes with the remaining number. Also `person_setup_link`,
  `person_totp_enabled`, `person_totp_reset`, `person_recovery_renewed`.
- **TOTP:** RFC 6238 (SHA-1, 6 digits, 30 s), ±1 time step. The secret is stored encrypted in the database
  (SecretBox); each time step is only valid once (protection against reusing a code). Recovery codes only
  as SHA-256, each valid once. Additional throttling per person: 10 failed attempts in 15 minutes, across
  all hosts and IPs. Error messages do not reveal whether password, name or code was wrong.
- **Passkeys:** challenge 5 minutes, single use, in memory; audit
  `person_passkey_added`/`person_passkey_removed`, sign-ins with `passkey` or `passkey_hw` (hardware
  token).
- **Requirements change:** if a host requires more than it did at sign-in (e.g. now also a password), the
  old sign-in is no longer valid. People who are blocked or no longer have access lose it immediately.
- **Setup link:** stored only as SHA-256, 7 days, one per person; requests only with the `Origin` of the
  controller domain. Personal cookie `tesseract_person` on the controller domain: `HttpOnly`,
  `SameSite=Strict`.
- **Better closed than open:** if the node cannot reach the controller or `TESSERACT_DOMAIN` is missing,
  the host answers with `503`. If an outdated config still contains the sign-in although it has been
  turned off, the answer is `403`.
- The service behind the host sees the session cookie (it is only valid for this host).

## Combinations

- **Order:** internal only → IP filter → certificate → WAF → bot protection → Authelia → host sign-in →
  service. With a certificate requirement, both are needed.
- **By network (1.35):** with “Security by network”, the sign-in can be turned on or off per network, e.g.
  without sign-in from the home network and with sign-in from the internet.
- **Areas:** per area “like host”, “with sign-in” or “without sign-in” – e.g. `/api` without sign-in for
  apps. An area can also turn on the sign-in only for certain paths.
- **Logs:** rejected requests (redirect to the sign-in page, 401) have the reason “not signed in”
  (`login`).

## Interface

| Method & path | Purpose |
|---|---|
| `GET /api/hostauth/{id}/verify` | Caddy (`forward_auth`): 204 or redirect/401 |
| `GET /api/hostauth/{id}/info` | data for the sign-in page |
| `POST /api/hostauth/{id}/login` | sign in, response: address with one-time code |
| `GET /api/hostauth/{id}/callback` | via the host domain: redeem code, set cookie |
| `GET /api/hostauth/{id}/logout` | via the host domain: sign out |
| `POST /api/hostauth/person/logout` | sign the person out on this device |
| `POST /api/persons/{id}/setup-link` · `DELETE …` | create/revoke setup link (admin) |
| `DELETE /api/persons/{id}/totp` | reset TOTP (admin) |
| `GET /api/account/{token}` | setup page `/a/…`: status |
| `POST /api/account/{token}/totp/start` · `…/totp/confirm` | set up TOTP |
| `POST /api/account/{token}/recovery` | new recovery codes |
| `POST /api/account/{token}/passkeys/options` · `POST …/passkeys` · `DELETE …/passkeys/{id}` | the person's passkeys |
| `DELETE /api/persons/{id}/passkeys/{passkey_id}` | remove a passkey (admin) |
| `POST /api/hostauth/{id}/passkey/options` | challenge for signing in with a passkey |

Host fields: `login`, `login_hours`, `login_password_required`, `login_factor` (`none` | `totp` |
`passkey` | `any`), `login_passkey_hardware`, `login_password` (write only); output
`login_password_set`, `login_password_changed_at`, `login_sessions`. Areas: `login`.
