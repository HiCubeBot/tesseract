# Privacy

[Deutsch](../datenschutz.md) · **English**

Settings › Privacy shows which personal data Tesseract stores and, if you want, sets data-minimising
values. This is **not legal advice**: whether an organisation complies with the GDPR also depends on what it
uses Tesseract for and what the services behind it store.

Nothing changes by itself after an update. All time limits below are off by default, except for log
retention (14 days).

## What is stored where

| Data | Place | Default limit | Recommended |
|---|---|---|---|
| Access logs (IP, URL, device, user agent) | database | 14 days | 14 days, IP shortened after 7 days |
| Caddy's access and WAF log | file on each node | by size | 14 days |
| Access logs in the external store | Loki, VictoriaLogs | 90 days | 14 days, IP shortened |
| Addresses for “distinct addresses” | database | none | identifier, key changes monthly |
| Locations and warnings | database | like logs | off or deliberately on |
| Audit log (names, IP) | database | none | 180 days |
| People, devices, invitations | database | until deleted | until deleted |
| Backups | your own target, encrypted | 14 copies | at most 30 copies |

Daily statistics (requests per host, status codes, clients) contain no people and are kept.

## Applying recommended settings

The button first shows a preview: what changes and how many entries will be deleted or shortened.
Individual items can be deselected. As soon as data would be lost, explicit confirmation is required –
create a backup first if you still need the data. The same procedure applies to “Custom values”. Every
change is recorded in the audit log.

`TESSERACT_LOGS_DAYS` in `.env` takes precedence and can only be changed there. The retention of the
external log store is set in a different container:

```bash
VICTORIALOGS_RETENTION=14d
LOKI_RETENTION=336h
```

Then restart the container and confirm the item. If Tesseract reads logs and statistics from this store,
both will only go back that far.

## Consequences of the individual items

- **Shortening IP addresses** (IPv4 to /24, IPv6 to /48): until the limit, the full address is kept because
  the auto-ban, WAF and sign-in throttling need it. After that, search and sender analysis only find the
  network. Active bans keep the full address until they end. In the audit log, addresses stay until its own
  limit, because entries cannot be changed there.
- **External log store:** entries cannot be shortened there later. Tesseract therefore shortens them before
  sending. Entries already sent stay until the store's retention ends.
- **URL parameters:** `/search?q=name` becomes `/search?q=***`. Caddy's log files still contain them in full
  until their limit; otherwise WAF hits could not be matched.
- **Counting visitors:** an HMAC is stored instead of the address. At the end of the month, key and
  identifiers disappear and only the number remains. Someone who visits in two months counts twice.
- **Log files:** from Caddy 2.11 the file rotates daily. If a node reports no Caddy version, it rotates after
  10 MB and may stay longer with little traffic.
- **Locations off:** deletes all stored locations; warnings about unusual location changes
  ([standorte.md](standorte.md)) no longer happen.

## Audit log and checksum chain

With a time limit, Tesseract only ever deletes the oldest entries. The checksum of the last deleted entry is
kept as a checkpoint, and verification starts there. Tampering is still detected. The “Audit log” page shows
the number of deleted entries.

## Data export and erasure

Under **Users** › person:

- **Data export** (JSON or CSV): master data, groups, granted hosts, devices, invitations, sign-ins,
  locations, requests of the devices and audit log entries. Keys, codes and passwords are not included. The
  export also contains entries that may mention other people – review it before passing it on.
- **Delete** removes the person with devices, sign-ins and locations. The name stays in the audit log, and
  the requests stay in the log without a device.
- **Delete with all traces** also removes the requests of the devices and replaces the name in the audit log
  and the hosts' history with a pseudonym. To do this, Tesseract verifies the chain, recalculates it from the
  first changed entry and records the old and new checksum. If the chain is damaged, the process stops
  without deleting anything.

The name is searched as a whole word. If someone else has the same name, their entries are affected too. The
external log store, backups, the Git history and LDAP are out of reach; Tesseract points this out before
deleting.

## What you have to do yourself

Confirm with date and note: the privacy policy mentions logging, users are informed, data processing
agreements are in place, the records of processing activities are up to date. The list “Connections to third
parties” shows which third parties are involved.
