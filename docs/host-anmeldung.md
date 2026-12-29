# Host-Anmeldung durch Tesseract

**Deutsch** · [English](en/host-anmeldung.md)

Ein Host lässt sich mit einer eingebauten Anmeldung schützen – ohne Authelia und ohne
Gerätezertifikat. Gedacht z. B. für eine Seite, die man schnell mit jemandem teilen will.
Einstellung: Host › Sicherheit › **Host-Anmeldung**.

| Weg | Gehört zu | Ab Version |
|---|---|---|
| Gemeinsames Passwort | dem Host – gilt nur für diesen Host | 1.32 |
| TOTP (Authenticator-App) | der Person – gilt für alle Hosts | 1.33 |
| Passkey / Hardware-Token (WebAuthn) | der Person – gilt für alle Hosts | 1.34 |

Pro Host wählbar: **Gemeinsames Passwort verlangen** (an/aus) und **Faktor der Person** –
keiner, TOTP, Passkey/Hardware-Token oder „TOTP oder Passkey“. Mindestens eins von beiden muss
gesetzt sein. Beispiele:

| Passwort | Faktor | Ergebnis |
|---|---|---|
| an | keiner | gemeinsames Passwort (zum Teilen) |
| an | TOTP | Passwort + Code der Person |
| an | Passkey | Passwort + Token als zweiter Faktor |
| aus | Passkey | passwortlos mit Passkey/Token |
| aus | TOTP | nur Code (nicht empfohlen) |

Mit einem Faktor dürfen sich die Personen anmelden, die für den Host freigegeben sind (Host ›
Zugriff, direkt oder über eine Gruppe). Bei TOTP mit Name oder E-Mail plus Code, beim Passkey
ohne Namen (der Browser bietet die passenden Schlüssel an).

## Passkeys und Hardware-Token

- Einrichten über denselben Einrichtungslink wie TOTP: **Sicherheitsschlüssel hinzufügen**
  (YubiKey, Nitrokey, SoloKey – USB/NFC) oder **Passkey dieses Geräts** (Fingerabdruck,
  Gesicht, PIN). Mehrere pro Person (z. B. Haupt- und Ersatz-Token), höchstens 10.
- Entfernen: auf der Einrichtungsseite oder vom Admin unter Nutzer › Person. Das beendet die
  Anmeldungen der Person mit Passkey.
- **Nur Hardware-Token** (pro Host): Es zählen nur gerätegebundene Schlüssel. Erkannt am
  WebAuthn-Flag „backup eligible“: Synchronisierte Passkeys (iCloud-Schlüsselbund, Google
  Passwortmanager, 1Password …) setzen es, Sicherheitsschlüssel nicht. Eine Prüfung der
  Attestation bzw. eine Liste erlaubter Hersteller gibt es bewusst nicht – Browser geben die
  Hersteller-Kennung (AAGUID) oft nicht heraus; sie wird gespeichert, wenn vorhanden.
- Nutzerprüfung (PIN/Biometrie) am Schlüssel ist Pflicht, Signatur-Zähler wird nachgeführt.

### Relying-Party-ID

WebAuthn bindet einen Schlüssel an eine Domain (RP-ID). Die Anmeldeseite läuft immer unter der
Controller-Domain (`/h/<id>`), deshalb ist die RP-ID `TESSERACT_DOMAIN` – genau wie bei den
Passkeys der Admins. Ein Passkey gilt so für **alle** Hosts, auch unter ganz anderen Domains
(`fotos.example.org`, `nas.andere-domain.de`): Der Browser spricht beim Anmelden nur mit der
Controller-Domain, der Host bekommt danach nur den Einmal-Code. Eine Anmeldeseite unter der
Host-Domain (`/.tesseract/login`) ist deshalb nicht nötig.

Folgen: Nach einem Umzug auf eine andere `TESSERACT_DOMAIN` müssen alle Passkeys neu angelegt
werden. Admin- und Personen-Passkeys liegen in getrennten Tabellen; derselbe Schlüssel kann
nicht in beiden stehen. Ohne HTTPS (außer `localhost`) gehen Passkeys nicht.

## TOTP einrichten

1. Nutzer › Person › **Einrichtungslink** erzeugt einen Link `https://<TESSERACT_DOMAIN>/a/…`
   (7 Tage gültig, mit QR-Code). Ein neuer Link macht den alten ungültig.
2. Die Person öffnet den Link, scannt den QR-Code mit ihrer App (Aegis, 2FAS, Google
   Authenticator …) und bestätigt mit einem Code.
3. Danach zeigt die Seite einmalig **10 Wiederherstellungscodes** (zum Speichern als Datei).
   Mit dem Link lassen sich neue Codes erzeugen (mit aktuellem Code) oder ein neues Handy
   einrichten.

Zurücksetzen (Handy verloren): Nutzer › Person › TOTP › **Zurücksetzen** – beendet die
Anmeldungen der Person mit TOTP. Danach neuen Einrichtungslink schicken.

**Gerät merken:** Wer TOTP oder einen Passkey einmal benutzt hat, ist auf diesem Gerät
12 Stunden (mit „Dieses Gerät 30 Tage merken“ 30 Tage) als Person bekannt. Weitere Hosts mit
demselben Faktor fragen dann nicht noch einmal („Weiter als …“) – ein gemeinsames Passwort aber
schon, es gilt immer nur für seinen Host. Ein Passkey ersetzt dabei kein TOTP und umgekehrt;
ein synchronisierter Passkey reicht nicht für Hosts mit „Nur Hardware-Token“. „Nicht du?
Abmelden“ auf der Anmeldeseite beendet das.

Der Dienst bekommt die angemeldete Person in den Headern `Remote-User` (Name) und
`Remote-Email`. Vom Client mitgeschickte Header gleichen Namens löscht Caddy vorher.

## Ablauf

```
Browser ──► Caddy (Host) ── forward_auth ──► Controller  /api/hostauth/<id>/verify
   │            │                                 │ 204 = angemeldet → weiter zum Dienst
   │            │◄──── 302 + State-Cookie ────────┘ sonst Weiterleitung zur Anmeldeseite
   ▼
https://<TESSERACT_DOMAIN>/h/<id>   Anmeldeseite (öffentlicher Pfad)
   │  POST /api/hostauth/<id>/login  → Einmal-Code (60 s)
   ▼
https://<host>/.tesseract/auth/callback?code=…   Caddy → Controller: Cookie setzen, zurück
```

1. Caddy fragt bei jeder Anfrage per `forward_auth` beim Controller nach und schickt die
   Cookies der Host-Domain mit. Der lokale Node geht direkt an den Controller
   (`TESSERACT_CONTROLLER_UPSTREAM`), Agent-Nodes über `https://<TESSERACT_DOMAIN>`.
2. Ohne gültige Anmeldung leitet Tesseract auf die Anmeldeseite unter der Controller-Domain um.
   Bilder, Skripte und APIs (kein `Accept: text/html`, nicht GET/HEAD) bekommen `401` statt
   einer Weiterleitung.
3. Nach dem Anmelden geht es mit einem Einmal-Code zurück zum Host. Der Controller tauscht ihn
   unter `/.tesseract/auth/callback` gegen das Sitzungs-Cookie und leitet auf die ursprüngliche
   Seite weiter.

Die Anmeldeseite und `/api/hostauth/*` sind auf der Controller-Domain immer öffentlich – auch
mit `TESSERACT_ADMIN_NETWORKS` und „Oberfläche nur mit Admin-Zertifikat“. Die Controller-Domain
muss deshalb von dort erreichbar sein, wo die Nutzer des Hosts herkommen.

Abmelden: `https://<host>/.tesseract/auth/logout`.

## Sicherheit

- **Passwort:** nur als argon2-Hash gespeichert, nie ausgeliefert, nicht im Verlauf (dort steht
  nur der Zeitpunkt der Änderung). Mindestens 8 Zeichen, „Erzeugen“ schlägt 16 Zeichen vor. Ein
  neues Passwort oder das Abschalten beendet alle Anmeldungen am Host.
- **Cookies:** `__Host-tesseract-auth` – nur für genau diese Host-Domain (keine Subdomains),
  `Secure`, `HttpOnly`, `SameSite=Lax`, Laufzeit einstellbar (1 Stunde bis 30 Tage). Gespeichert
  wird nur der SHA-256 des Tokens. Der Host ist deshalb immer nur über HTTPS erreichbar (Port 80
  leitet um).
- **Login-CSRF:** Vor dem Sprung zur Anmeldeseite setzt der Host ein State-Cookie
  (`__Host-tesseract-state`, 15 Minuten). Der Einmal-Code gilt nur zusammen mit diesem Cookie –
  ein fremder Code lässt sich niemandem unterschieben.
- **CSRF bei der Anmeldung:** `POST /login` nur mit JSON und `Origin` (bzw. `Referer`) der
  Controller-Domain.
- **Keine offene Weiterleitung:** Zurück geht es nur auf einen Pfad (`/…`, nie `//…`) unter dem
  Namen des Hosts aus der Datenbank. Bei Wildcard-Hosts muss der Name zur Wildcard passen.
- **Bremse:** 5 Fehlversuche pro IP (IPv6 als /64) und Host in 15 Minuten, dann `429`. Dazu
  30 Anmeldeversuche pro Minute und IP. Fehlversuche zählen für die **Auto-Sperre** (gleiche
  Schwelle wie WAF-Treffer, Grund „Fehlanmeldungen/WAF-Treffer“).
- **Audit-Log:** `host_login`, `host_login_failed`, `host_logout` mit Host und IP – bei TOTP
  mit der Person, Wiederherstellungscodes mit verbleibender Anzahl. Dazu
  `person_setup_link`, `person_totp_enabled`, `person_totp_reset`,
  `person_recovery_renewed`.
- **TOTP:** RFC 6238 (SHA-1, 6 Stellen, 30 s), ±1 Zeitschritt. Das Geheimnis liegt
  verschlüsselt in der Datenbank (SecretBox); jeder Zeitschritt gilt nur einmal (Schutz vor
  Wiederverwendung eines Codes). Wiederherstellungscodes nur als SHA-256, je einmal gültig.
  Zusätzliche Bremse pro Person: 10 Fehlversuche in 15 Minuten, über alle Hosts und IPs.
  Fehlermeldungen verraten nicht, ob Passwort, Name oder Code falsch war.
- **Passkeys:** Challenge 5 Minuten, einmal verwendbar, im Speicher; Audit
  `person_passkey_added`/`person_passkey_removed`, Anmeldungen mit `passkey` bzw.
  `passkey_hw` (Hardware-Token).
- **Anmeldung ändert sich:** Verlangt ein Host mehr als bei der Anmeldung (z. B. jetzt
  zusätzlich ein Passwort), gilt die alte Anmeldung nicht mehr. Gesperrte oder nicht mehr
  freigegebene Personen verlieren den Zugang sofort.
- **Einrichtungslink:** nur als SHA-256 gespeichert, 7 Tage, einer pro Person; Anfragen nur
  mit `Origin` der Controller-Domain. Personen-Cookie `tesseract_person` auf der
  Controller-Domain: `HttpOnly`, `SameSite=Strict`.
- **Lieber zu als offen:** Kann der Node den Controller nicht erreichen oder fehlt
  `TESSERACT_DOMAIN`, antwortet der Host mit `503`. Steht in einer veralteten Config noch die
  Anmeldung, obwohl sie abgeschaltet ist, gibt es `403`.
- Der Dienst hinter dem Host sieht das Sitzungs-Cookie (es gilt nur für diesen Host).

## Kombinationen

- **Reihenfolge:** Nur intern → IP-Filter → Zertifikat → WAF → Bot-Schutz → Authelia →
  Host-Anmeldung → Dienst. Mit Zertifikatspflicht braucht man beides.
- **Je nach Netz (1.35):** Mit „Sicherheit je nach Netz“ lässt sich die Anmeldung pro Netz
  ein- oder abschalten, z. B. aus dem Heimnetz ohne Anmeldung, aus dem Internet mit.
- **Bereiche:** Pro Bereich „wie Host“, „mit Anmeldung“ oder „ohne Anmeldung“ – z. B. `/api`
  ohne Anmeldung für Apps. Ein Bereich kann die Anmeldung auch nur für einzelne Pfade
  einschalten.
- **Logs:** Abgewiesene Anfragen (Weiterleitung zur Anmeldung, 401) haben den Grund
  „nicht angemeldet“ (`login`).

## Schnittstelle

| Methode & Pfad | Zweck |
|---|---|
| `GET /api/hostauth/{id}/verify` | Caddy (`forward_auth`): 204 oder Weiterleitung/401 |
| `GET /api/hostauth/{id}/info` | Daten für die Anmeldeseite |
| `POST /api/hostauth/{id}/login` | Anmelden, Antwort: Adresse mit Einmal-Code |
| `GET /api/hostauth/{id}/callback` | über die Host-Domain: Code einlösen, Cookie setzen |
| `GET /api/hostauth/{id}/logout` | über die Host-Domain: abmelden |
| `POST /api/hostauth/person/logout` | Person auf diesem Gerät abmelden |
| `POST /api/persons/{id}/setup-link` · `DELETE …` | Einrichtungslink erzeugen/widerrufen (Admin) |
| `DELETE /api/persons/{id}/totp` | TOTP zurücksetzen (Admin) |
| `GET /api/account/{token}` | Einrichtungsseite `/a/…`: Stand |
| `POST /api/account/{token}/totp/start` · `…/totp/confirm` | TOTP einrichten |
| `POST /api/account/{token}/recovery` | neue Wiederherstellungscodes |
| `POST /api/account/{token}/passkeys/options` · `POST …/passkeys` · `DELETE …/passkeys/{id}` | Passkeys der Person |
| `DELETE /api/persons/{id}/passkeys/{passkey_id}` | Passkey entfernen (Admin) |
| `POST /api/hostauth/{id}/passkey/options` | Challenge für die Anmeldung mit Passkey |

Host-Felder: `login`, `login_hours`, `login_password_required`, `login_factor`
(`none` | `totp` | `passkey` | `any`), `login_passkey_hardware`, `login_password` (nur
schreiben); Ausgabe
`login_password_set`, `login_password_changed_at`, `login_sessions`. Bereiche: `login`.
