# Locations and unusual location changes

[Deutsch](../standorte.md) · **English**

Since version 1.42 ([#52](https://github.com/HiCubeBot/tesseract/issues/52)), Tesseract remembers
where a person connects from and warns if that does not add up – for example when the same device
appears in Berlin and New York shortly after each other. This helps to spot a copied certificate or a
hijacked account early.

## Where do I find this?

- **Users › person › Locations** (`#/users/<id>/locations`): map, list of places (place, network
  operator, devices, requests, last seen), history by device, IP address and hour, warnings. The IP
  address in the history leads to the logs of exactly that hour.
- **Users**: open warnings of all people (“Unusual locations”), the hint “Check location” at the
  person, suspended devices with **Release**.
- **Settings › General › Locations**: on/off, reaction per rule, maximum speed, how long “Known”
  lasts.
- **Audit log**: every finding (`location_alert` or `location_warning`), “Known”, “Resolved”,
  suspension and release.

## Where does the data come from?

- **Devices with a certificate:** when reading the access logs. Every request of a device is
  aggregated with its place (GeoIP): one entry per device × IP address × hour with the number of
  requests. This happens in the controller and therefore works the same with SQLite, Loki and
  VictoriaLogs.
- **People without a certificate (host sign-in):** on every successful
  [host sign-in](host-anmeldung.md). Failed attempts deliberately do not count – otherwise someone
  could distort the history or trigger a block with wrong sign-ins.
- **Place:** always the country (country database); city and coordinates only with a city database;
  network operator (ASN) with the ASN database (see [deployment.md](deployment.md#geoip-optional)).
  Without coordinates, Tesseract only checks new countries and network operators, not distances.
- **Known networks** (Settings › Integrations › Networks, e.g. “Home network”, “VPN”) appear in the
  list with their name instead of a place and are never unusual. The same goes for private addresses
  (LAN).

## Rules

| Rule | When | Tolerance |
|---|---|---|
| Impossible travel | distance to the last place divided by the time in between exceeds the maximum speed (default 900 km/h, roughly an aircraft) | only from 300 km (GeoIP is imprecise); mobile networks and VPN: double distance and speed |
| Simultaneous use | the same device within 15 minutes at two places at least 300 km apart | as above |
| New country | a country the person never connected from in the retained period | – |
| New network provider | a network operator (ASN) the person never used | mobile networks and VPN do not count |
| Data center | the network operator is a hosting or cloud provider (AWS, Google Cloud, Azure, Hetzner, OVH, DigitalOcean …) – typical of proxies, rented servers and Tor exits | once per network operator |

A person's first place is never unusual. The same warning for the same IP address appears at most once
a day. Tesseract recognises mobile, VPN and data center networks by the network operator's name.

## Reaction per rule

| Reaction | What happens |
|---|---|
| off | the rule is not checked |
| show only (default) | warning under Users and in the audit log (`location_alert`), no notification |
| notify | additionally the event **Unusual location change** (Settings › Notifications, audit `location_warning`) |
| Suspend device | additionally the device is suspended (event **Device suspended**) |

**Suspended** means: the certificate stays valid and is not revoked, but Caddy no longer lets the
device through (it is missing from the access lists, and the config is applied again immediately). The
Tesseract web interface by certificate does not work either. The person's current host sign-ins are
ended. Under **Users** or **Locations** you release the device with one click; open warnings for this
device then count as resolved. Admin devices for “Admin certificate only” are deliberately not locked
out – otherwise a false warning could lock out the admin.

For people without a certificate (host sign-in) there is no device: “Suspend device” then ends all of
the person's sign-ins and rejects the unusual one.

After updating to 1.42, everything is turned on and every rule is set to **show only**.

## Known and Resolved

- **Known**: the place is fine (holiday, new provider). The warning's country or network operator
  counts as normal for this person for as many days as set in the settings (default 14) and triggers no
  new warning until then.
- **Resolved**: close the warning without creating an exception.

## Privacy

Location data is personal data. Tesseract therefore keeps it to a minimum:

- **Can be turned off:** Settings › General › Locations. Turning it off immediately deletes all stored
  locations, warnings and exceptions, and nothing is recorded any more.
- **Retention like the logs:** locations and warnings are deleted with the log retention (`logs_days`,
  default 14 days), as are expired exceptions. There are no permanent daily values as in the
  statistics.
- **Aggregated:** per device, IP address and hour, only place, network operator, host and count are
  stored – no paths, no content.
- **Imprecise:** GeoIP only knows the approximate place of the network operator (coordinates rounded to
  about 1 km), not where a person actually is.
- **Admins only:** the pages and the interface (`/api/persons/<id>/locations`, `/api/locations/…`) are
  only for admins; the roles “Read” and “Own services” do not see them.
- **Local:** everything stays in the controller's database; no third-party services are queried.
  Backups contain the data (like the logs in SQLite).
- **Transparency:** tell the people whose devices you manage that their requests are logged, including
  the approximate place (e.g. in the invitation or a usage policy). In companies, this usually has to
  be agreed with the works council or data protection officer.

More on this topic: [datenschutz.md](datenschutz.md).

## Interface

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/persons/{id}/locations?days=30` | places, history and warnings of a person |
| GET | `/api/locations/alerts?status=open\|all&person_id=` | warnings |
| POST | `/api/locations/alerts/{id}/known` (`{"days": 14}`) | mark as known |
| POST | `/api/locations/alerts/{id}/close` | resolved |
| GET/PUT | `/api/locations/settings` | `enabled`, `rules`, `speed_kmh`, `known_days` |
| POST | `/api/devices/{id}/suspend` / `/unsuspend` | suspend / release a device |

Logic: `backend/src/tesseract/locations.py`, tables `locations`, `location_alerts`, `location_known`
(migration `0040`).
