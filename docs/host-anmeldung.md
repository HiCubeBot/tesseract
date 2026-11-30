# Host-Anmeldung durch Tesseract

Ein Host lässt sich mit einer eingebauten Anmeldung schützen – ohne Authelia und ohne
Gerätezertifikat. Gedacht z. B. für eine Seite, die man schnell mit jemandem teilen will.
Einstellung: Host › Sicherheit › **Host-Anmeldung**.

| Weg | Gehört zu | Ab Version |
|---|---|---|
| Gemeinsames Passwort | dem Host – gilt nur für diesen Host | 1.32 |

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
- **Audit-Log:** `host_login`, `host_login_failed`, `host_logout` mit Host und IP.
- **Lieber zu als offen:** Kann der Node den Controller nicht erreichen oder fehlt
  `TESSERACT_DOMAIN`, antwortet der Host mit `503`. Steht in einer veralteten Config noch die
  Anmeldung, obwohl sie abgeschaltet ist, gibt es `403`.
- Der Dienst hinter dem Host sieht das Sitzungs-Cookie (es gilt nur für diesen Host).

## Kombinationen

- **Reihenfolge:** Nur intern → IP-Filter → Zertifikat → WAF → Bot-Schutz → Authelia →
  Host-Anmeldung → Dienst. Mit Zertifikatspflicht braucht man beides.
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

Host-Felder: `login`, `login_hours`, `login_password` (nur schreiben); Ausgabe
`login_password_set`, `login_password_changed_at`, `login_sessions`. Bereiche: `login`.
