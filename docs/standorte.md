# Standorte und auffällige Ortswechsel

**Deutsch** · [English](en/standorte.md)

Seit Version 1.42 ([#52](https://github.com/HiCubeBot/tesseract/issues/52)) merkt sich
Tesseract, von wo eine Person zugreift, und warnt, wenn das nicht zusammenpasst – etwa wenn
dasselbe Gerät kurz nacheinander in Berlin und New York auftaucht. Das hilft, ein kopiertes
Zertifikat oder ein fremdes Konto früh zu erkennen.

## Wo finde ich das?

- **Nutzer › Person › Standorte** (`#/users/<id>/locations`): Karte, Liste der Orte (Ort,
  Netzbetreiber, Geräte, Zugriffe, zuletzt), Verlauf je Gerät, IP-Adresse und Stunde, Warnungen.
  Die IP-Adresse im Verlauf führt zu den Logs aus genau dieser Stunde.
- **Nutzer**: offene Warnungen aller Personen („Auffällige Standorte“), an der Person der Hinweis
  „Standort prüfen“, vorläufig gesperrte Geräte mit **Freigeben**.
- **Einstellungen › Allgemein › Standorte**: an/aus, Reaktion je Regel, Höchstgeschwindigkeit,
  wie lange „Bekannt“ gilt.
- **Audit-Log**: jeder Fund (`location_alert` bzw. `location_warning`), „Bekannt“, „Erledigt“,
  vorläufige Sperre und Freigabe.

## Woher kommen die Daten?

- **Geräte mit Zertifikat:** beim Einlesen der Zugriffs-Logs. Jede Anfrage eines Geräts wird
  mit ihrem Ort (GeoIP) verdichtet: ein Eintrag je Gerät × IP-Adresse × Stunde mit der Anzahl der
  Zugriffe. Das passiert im Controller beim Einlesen und funktioniert deshalb gleich mit SQLite,
  Loki und VictoriaLogs.
- **Personen ohne Zertifikat (Host-Anmeldung):** bei jeder erfolgreichen
  [Host-Anmeldung](host-anmeldung.md). Fehlgeschlagene Versuche zählen bewusst nicht – sonst
  könnte jemand mit falschen Anmeldungen den Verlauf verfälschen oder eine Sperre auslösen.
- **Ort:** Land immer (Länder-Datenbank), Stadt und Koordinaten nur mit einer Stadt-Datenbank,
  Netzbetreiber (ASN) mit der ASN-Datenbank (siehe [deployment.md](deployment.md)). Ohne
  Koordinaten prüft Tesseract nur neue Länder und Netzbetreiber, keine Entfernungen.
- **Bekannte Netze** (Einstellungen › Integrationen › Netze, z. B. „Heimnetz“, „VPN“) stehen mit
  ihrem Namen statt eines Orts in der Liste und gelten nie als auffällig. Private Adressen
  (LAN) ebenso.

## Regeln

| Regel | Wann | Toleranz |
|---|---|---|
| Unmöglicher Ortswechsel | Entfernung zum letzten Ort geteilt durch die Zeit dazwischen ist größer als die Höchstgeschwindigkeit (Standard 900 km/h, etwa ein Flugzeug) | erst ab 300 km (GeoIP ist ungenau); Mobilfunk und VPN: doppelte Entfernung und Geschwindigkeit |
| Gleichzeitige Nutzung | dasselbe Gerät innerhalb von 15 Minuten an zwei Orten, die mindestens 300 km auseinanderliegen | wie oben |
| Neues Land | ein Land, aus dem die Person im aufbewahrten Zeitraum nie kam | – |
| Neuer Netzbetreiber | ein Netzbetreiber (ASN), den die Person nie nutzte | Mobilfunk und VPN zählen nicht |
| Rechenzentrum | Netzbetreiber ist ein Hoster oder eine Cloud (AWS, Google Cloud, Azure, Hetzner, OVH, DigitalOcean …) – typisch für Proxys, gemietete Server und Tor-Ausgänge | einmal je Netzbetreiber |

Der erste Ort einer Person ist nie auffällig. Dieselbe Warnung für dieselbe IP-Adresse gibt es
höchstens einmal am Tag. Mobilfunk-, VPN- und Rechenzentrums-Netze erkennt Tesseract am Namen
des Netzbetreibers.

## Reaktion je Regel

| Reaktion | Was passiert |
|---|---|
| aus | Regel wird nicht geprüft |
| nur anzeigen (Standard) | Warnung unter Nutzer und im Audit-Log (`location_alert`), keine Benachrichtigung |
| benachrichtigen | zusätzlich das Ereignis **Auffälliger Standortwechsel** (Einstellungen › Benachrichtigungen, Audit `location_warning`) |
| Gerät vorläufig sperren | zusätzlich wird das Gerät vorläufig gesperrt (Ereignis **Gerät vorläufig gesperrt**) |

**Vorläufig gesperrt** heißt: Das Zertifikat bleibt gültig und wird nicht widerrufen, aber
Caddy lässt das Gerät nicht mehr durch (es fehlt in den Freigabelisten, die Config wird sofort
neu übertragen). Auch die Tesseract-Oberfläche per Zertifikat geht dann nicht. Laufende
Host-Anmeldungen der Person werden beendet. Unter **Nutzer** bzw. **Standorte** gibst du das
Gerät mit einem Klick wieder frei; offene Warnungen zu diesem Gerät gelten damit als erledigt.
Admin-Geräte für „Oberfläche nur mit Admin-Zertifikat“ sperrt das bewusst nicht aus – sonst
könnte eine Fehlwarnung den Admin aussperren.

Bei Personen ohne Zertifikat (Host-Anmeldung) gibt es kein Gerät: „Gerät vorläufig sperren“
beendet dort alle Anmeldungen der Person und lehnt die auffällige Anmeldung ab.

Nach dem Update auf 1.42 ist alles eingeschaltet und jede Regel steht auf **nur anzeigen**.

## Bekannt und Erledigt

- **Bekannt**: Der Ort ist in Ordnung (Urlaub, neuer Anbieter). Das Land bzw. der Netzbetreiber
  der Warnung gilt für die Person so viele Tage als normal, wie unter Einstellungen eingestellt
  (Standard 14), und löst bis dahin keine neue Warnung aus.
- **Erledigt**: Warnung schließen, ohne eine Ausnahme anzulegen.

## Datenschutz

Standortdaten sind personenbezogen. Tesseract hält sie deshalb knapp:

- **Abschaltbar:** Einstellungen › Allgemein › Standorte. Beim Abschalten werden alle
  gespeicherten Standorte, Warnungen und Ausnahmen sofort gelöscht, und es wird nichts mehr
  erfasst.
- **Aufbewahrung wie die Logs:** Standorte und Warnungen werden mit der Log-Aufbewahrung
  (`logs_days`, Standard 14 Tage) gelöscht, abgelaufene Ausnahmen ebenso. Es gibt keine
  dauerhaften Tageswerte wie bei der Statistik.
- **Verdichtet:** gespeichert wird je Gerät, IP-Adresse und Stunde nur Ort, Netzbetreiber, Host
  und Anzahl – keine Pfade, keine Inhalte.
- **Ungenau:** GeoIP kennt nur den ungefähren Ort des Netzbetreibers (Koordinaten auf etwa 1 km
  gerundet), nicht den Aufenthaltsort einer Person.
- **Nur Admins:** Die Seiten und die Schnittstelle (`/api/persons/<id>/locations`,
  `/api/locations/…`) sind nur für Admins; die Rollen „Lesen“ und „Eigene Dienste“ sehen sie nicht.
- **Lokal:** Alles bleibt in der Datenbank des Controllers, es werden keine Dienste Dritter
  gefragt. Sicherungen enthalten die Daten (wie die Logs in SQLite).
- **Transparenz:** Informiere die Personen, deren Geräte du verwaltest, dass ihre Zugriffe
  einschließlich ungefährem Ort protokolliert werden (z. B. in der Einladung oder einer
  Nutzungsrichtlinie). Im Unternehmen ist das in der Regel mit Betriebsrat bzw.
  Datenschutzbeauftragten abzustimmen.

Mehr zum Thema: [datenschutz.md](datenschutz.md).

## Schnittstelle

| Methode | Pfad | Zweck |
|---|---|---|
| GET | `/api/persons/{id}/locations?days=30` | Orte, Verlauf und Warnungen einer Person |
| GET | `/api/locations/alerts?status=open\|all&person_id=` | Warnungen |
| POST | `/api/locations/alerts/{id}/known` (`{"days": 14}`) | als bekannt markieren |
| POST | `/api/locations/alerts/{id}/close` | erledigt |
| GET/PUT | `/api/locations/settings` | `enabled`, `rules`, `speed_kmh`, `known_days` |
| POST | `/api/devices/{id}/suspend` / `/unsuspend` | Gerät vorläufig sperren / freigeben |

Logik: `backend/src/tesseract/locations.py`, Tabellen `locations`, `location_alerts`,
`location_known` (Migration `0040`).
