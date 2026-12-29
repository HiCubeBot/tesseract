# Admin sign-in and LDAP

[Deutsch](../anmeldung.md) · **English**

Settings › **Sign-in** and › **LDAP**. Sign-in only concerns the admins of the web interface.
People with access to hosts do not sign in here – they have device certificates or use the
[host sign-in](host-anmeldung.md) (password per host, TOTP and passkeys per person – with the same
relying party as the admin passkeys).

The **admin device certificate** (Settings › General › Access to the interface) remains the first
hurdle for every sign-in method: without an admin device, nobody even gets to the sign-in page.

## Passkeys

Sign in with a fingerprint, face, device PIN or security key (YubiKey …) – without user name and
password, and resistant to phishing.

- Create: Settings › Sign-in › *Add passkey* (while signed in, for your own account). Several
  passkeys per account are possible (e.g. laptop and a security key as a spare).
- Sign in: *Sign in with passkey* on the sign-in page.
- Passkeys only work for the controller domain (`TESSERACT_DOMAIN`). Create new ones after moving to
  another domain. They need HTTPS (`localhost` also works locally).
- Only the public key is stored; user verification on the device is mandatory.

## SSO via OpenID Connect

Create a **client** at the provider (confidential, “Authorization Code”) and enter the redirect
address shown on the page:

```
https://<TESSERACT_DOMAIN>/api/auth/sso/callback
```

In Tesseract: issuer, client ID, client secret and **who becomes an admin** – members of a group
(claim `groups`) or one of the approved email addresses. When saving, Tesseract checks the
provider's discovery.

| Provider | Issuer | Notes |
|---|---|---|
| Authelia | `https://auth.example.com` | client under `identity_providers.oidc.clients`, `scopes: [openid, profile, email, groups]`, `token_endpoint_auth_method: client_secret_basic` |
| Keycloak | `https://sso.example.com/realms/<realm>` | client scope with a “Group Membership” mapper (claim `groups`, without full path) |
| Authentik | `https://auth.example.com/application/o/<slug>/` | OAuth2/OpenID provider, scope `groups` returns the groups |
| Dex | `https://dex.example.com/dex` | scope `groups`; groups come from the connector (e.g. LDAP) |

- Flow: authorization code with PKCE, `state` and `nonce`; the ID token is verified via the
  provider's JWKS (signature, issuer, audience, expiry, nonce). If the groups are missing from the
  ID token, Tesseract asks the userinfo endpoint.
- The first sign-in creates an admin account without a password (user name from
  `preferred_username`). It can only sign in via SSO – or with a passkey that it creates itself.
- Every sign-in is in the audit log (`login` with the method, rejected ones as `login_failed`).

## Turning off password sign-in

Once SSO or a passkey is set up, you can turn off password sign-in. Tesseract prevents you from
removing the last way in. Emergency exit on the controller if the SSO provider fails:

```bash
docker compose exec tesseract tesseract admin password-login on
```

## People by device certificate

Under Users › person › “Access to Tesseract” you can allow individual people to open the web
interface – **only** from their devices with a client certificate, without a password or sign-in form
(default: no access).

| Role | May |
|---|---|
| Read | view overview, hosts, certificates, nodes, statistics and logs – change nothing; no settings, no audit log, no invitations, no `.p12` |
| Own services | only the hosts the person has been granted (directly, via a group or an area): statistics and history; plus “My access” with their own devices |
| Admin | everything an admin account may do – only password, passkeys and SSO belong to accounts and are missing |

- Identification happens on **every** request by the fingerprint that Caddy passes on – there is no
  session. Revoked or expired devices and blocked people lose access immediately.
- The controller checks the permissions centrally (`backend/src/tesseract/uiaccess.py`, allow list);
  the web interface only hides what the role may not do.
- If the person has a role, every one of their active devices counts.
- The audit log shows person and device, e.g. `Anna (iPhone)`.
- With “Admin certificate only”, Caddy also lets these people's devices through; password sign-in is
  then still reserved for the admin device.
- `TESSERACT_ADMIN_NETWORKS` does not apply to these devices: they also reach the web interface on the
  go (e.g. mobile data), identified by the fingerprint of their certificate. Everyone else –
  including password sign-in – stays limited to the admin networks. So that this also works when
  opening the page without `https://`, port 80 of the web interface then redirects everyone to HTTPS
  (there is no certificate over HTTP); only HTTPS turns away strangers without a certificate.
- The “Admin” group stays what it was: its devices are the second factor for admin accounts
  (password/passkey/SSO); they sign nobody in without a password.
- Emergency exit: password sign-in as admin always remains possible; `tesseract admin mtls off` turns
  off the certificate requirement.

## LDAP sync for people and groups

Take over people and groups from LDAP and sync them regularly (default: hourly).

- **Taken over:** name, email, blocked state and the members of the LDAP groups. Grants can then be
  attached to LDAP groups. Devices and certificates are still managed by Tesseract.
- **Anyone who is disabled in LDAP** (filter, e.g. `(nsAccountLock=TRUE)` or for AD
  `(userAccountControl:1.2.840.113556.1.4.803:=2)`) **or disappears from LDAP** is blocked; if
  revoking devices is enabled (default), all their certificates are revoked too – permanently. If the
  person becomes active in LDAP again, they are unblocked in Tesseract but need new devices.
- **Protection against misconfiguration:** if LDAP returns not a single person although some are
  already linked (wrong filter, wrong search base), the sync changes nothing.
- **Preview** shows beforehand what would be new, changed or blocked.
- A manually created person with the same name is linked instead of being created twice. The built-in
  “Admin” group and Tesseract's own groups are not touched.
- Templates for OpenLDAP/lldap, Active Directory and FreeIPA/389ds. Connection via `ldaps://` or
  `ldap://` with STARTTLS; the bind password is stored encrypted in the database.

## Interface

| Method & path | Purpose |
|---|---|
| `GET /api/auth/methods` | sign-in methods for the sign-in page (public) |
| `GET /api/auth/sso/start` · `GET /api/auth/sso/callback` | SSO sign-in |
| `POST /api/auth/passkey/options` · `POST /api/auth/passkey/login` | sign in with a passkey |
| `GET/POST /api/auth/passkeys` · `POST /api/auth/passkeys/options` · `DELETE /api/auth/passkeys/{id}` | your own passkeys |
| `GET/PUT /api/settings/admin-auth` | SSO and password sign-in |
| `GET/PUT /api/settings/ldap` · `POST /api/settings/ldap/sync[?dry_run=true]` | LDAP |
