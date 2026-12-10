# Frontend (Svelte 5 + Vite, ohne SvelteKit)

Code-Fassung des Designs **„Caddy Control“** – ein Webinterface für alle Caddy-Nodes.

Es gibt zwei Arten von Seiten:

- **Seiten (`pages/`)** – fertig an die API angebunden (ab Phase 1).
- **Prototyp-Screens (`screens/`)** – 1:1 aus dem Design, mit Beispieldaten. Sie erscheinen
  für alle Pfade, die noch keine echte Seite haben, mit einem gelben Hinweis „Prototyp“,
  und bleiben unter `#/design/<pfad>` als Referenz erreichbar.

## Starten

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (leitet /api an das Backend auf :8000 weiter)
npm run build      # statischer Build nach dist/
npm run check      # Typprüfung mit svelte-check
```

## Aufbau

```
frontend/src/
  app.css                 Design-Tokens + gemeinsame Klassen (.card, .field, .input, .table …)
  App.svelte              Anmelde-Prüfung, wählt Seite oder Prototyp-Screen
  routes.ts               echte Seiten (mit Parametern wie hosts/:id) und Prototyp-Screens
  ScreenIndex.svelte      Übersicht aller Seiten und Screens (#/screens)
  lib/
    api.ts                API-Client, Typen, Anzeige-Hilfen
    session.svelte.ts     Anmeldestatus; bei 401 zurück zum Login
    toast.svelte.ts       kurze Rückmeldungen
    hosts.ts · nodes.ts   Hilfen für Hosts und das Übertragen an Nodes
    router.svelte.ts      kleiner Hash-Router (#/hosts …), keine Abhängigkeit
    dc.svelte.ts          Brücke für die übernommene Screen-Logik (siehe unten)
    icons.ts              Strich-Icons als SVG-Pfade
    components/           wiederverwendbare Bausteine (idiomatisches Svelte 5, TypeScript),
                          u. a. ColumnChart, BarList, WorldMap (Natural Earth 1:110 Mio.,
                          gemeinfrei, über world-atlas; wird erst beim Anzeigen geladen)
  pages/                  echte Seiten: Login, Overview, Hosts, HostWizard, HostHistory, HostSecurity,
                          Certificates, Nodes, Users, Devices, Access, Settings…, Audit, Enroll
  screens/                30 Prototyp-Screens aus dem Canvas
```

### Komponenten (`frontend/src/lib/components`)

| Komponente | Zweck | Wichtige Props |
|---|---|---|
| `Sidebar` | Hauptnavigation | `active` |
| `Button` | Button oder Link | `variant` (primary/secondary/ghost/danger), `size`, `icon`, `label`, `href`, `disabled`, `onClick` |
| `StatusPill` | Status-Kennzeichen | `tone` (ok/warn/bad/mtls/neutral), `label`, `dot` |
| `AccessChip` | Gruppe/Person/Gerät in Freigaben | `kind`, `label`, `removable`, `onRemove` |
| `SegmentedControl` | Filter-Umschalter | `options`, `bind:selected`, `onChange` |
| `RangeBar` | Zeitraum einer Statistik-Seite: feste Bereiche, eigener Ausschnitt als Chip, Zurück, Herauszoomen (#51) | `tv` (`TimeView` aus `lib/timeview.svelte.ts`), `labels` |
| `LineChart` · `ColumnChart` | Verlaufsdiagramme; Ausschnitt per Ziehen (`lib/brush.svelte.ts`), Klick auf Punkt/Balken | `buckets`, `series`, `label`, `onselect(from, to)`, `onpick(bucket)` |
| `Toggle` | Schalter mit Beschreibung | `label`, `description`, `bind:checked` |
| `TextField` | Eingabefeld mit Hinweis/Fehler | `label`, `bind:value`, `hint`, `error`, `mono` |
| `SelectField` | Auswahlfeld | `label`, `options`, `bind:value` |
| `StatCard` | Kennzahl | `label`, `value`, `sub`, `tone`, `subTone` |
| `EventItem` | Zeile im Ereignis-Feed | `time`, `title`, `detail`, `tone` |
| `Alert` | Hinweisbanner | `tone` (info/ok/warn/bad), `title`, `text`, `actionLabel`, `actionHref` |
| `NodeCard` | Node mit Status | `nodeName`, `location`, `caddy`, `hosts`, `seen`, `status` |
| `EmptyState` | Leerer Zustand | `icon`, `title`, `text`, `actionLabel`, `actionHref` |
| `ConfirmDialog` | Bestätigung durch Eintippen | `title`, `text`, `word`, `confirmLabel`, `onConfirm`, `onCancel` |
| `PageHeader` | Seitenkopf mit Aktionen | `title`, `subtitle`, `crumb`, `primaryLabel`, `secondaryLabel` … |
| `AppShell` | Seitenrahmen mit Sidebar (schmal: Kopfleiste mit Menüknopf) | `active`, Inhalt als Kinder |
| `HostForm` | Felder eines Hosts (Domain, Node, Ziel, Optionen) | `bind:value`, `nodes`, `compact` |
| `CheckList` | Ergebnis der Vorab-Prüfungen | `checks`, `busy` |
| `Toasts` | Rückmeldungen unten rechts (einmal in `App.svelte`) | – |

Alle zusammen siehst du unter **`#/kit`**.

```svelte
<script lang="ts">
  import { Button, StatusPill } from './lib/components';
</script>

<StatusPill tone="warn" label="lokal geändert" />
<Button variant="primary" icon="plus" label="Host anlegen" href="#/host-new-1" />
```

### Screens (`frontend/src/screens`)

Die Screens sind automatisch aus dem Canvas übernommen und sehen 1:1 aus wie dort.
Sie nutzen bereits `Sidebar`, haben ihre Darstellung aber noch als Inline-Styles,
und ihre Logik steckt noch in einer Klasse `Component` mit `renderVals()`.
`lib/dc.svelte.ts` macht diese Klasse reaktiv (`this.setState` → Neuzeichnen).

Beim Ausbau einer Seite empfiehlt sich:

1. Wiederkehrende Teile durch die Komponenten ersetzen (Buttons, Pills, Karten …).
2. Die Daten aus `renderVals()` in `$state`/`$derived` überführen bzw. per `fetch` von der Controller-API holen.
3. Danach Klasse und `useDC` entfernen.

## Routen

**Echte Seiten (Phase 1):** `#/login` · `#/` Übersicht · `#/hosts` · `#/hosts/new` ·
`#/hosts/:id` (Bearbeiten, Tab Allgemein) · `#/hosts/:id/access` · `#/hosts/:id/security` ·
`#/hosts/:id/history` · `#/settings` · `#/audit`

Die Host-Seiten teilen sich den Kopf `HostHeader` (Domain, Status, Aktiv-Schalter, Tabs).
Die Personen-Seiten `#/users/:id/locations` (Standorte, 1.42) und `#/users/:id/stats`
(Statistik, 1.43) teilen sich `PersonHeader`; `#/users/:id` ist weiter die Nutzerliste mit
Seitenleiste und denselben Tabs. Die Statistik-Ansicht `PersonStatsView` nutzt auch
„Mein Zugang“ (`/stats/me`).

**Farbschema:** Alle Farben kommen aus den Tokens in `app.css`. Hell gilt bei
`prefers-color-scheme: light` oder `<html data-theme="light">`; `lib/theme.svelte.ts` setzt
`data-theme` nach Wahl in der Seitenleiste. Neue Komponenten nutzen nur Tokens, keine festen
Farben (Ausnahme: Diagrammfarben).

**Handy und Tablet:** Zwei Umbrüche – unter **820 px** ersetzt eine Kopfleiste mit Menüknopf
die Seitenleiste (`AppShell`), bis **640 px** gelten die Handy-Regeln. Für neue Seiten:

- Tabellen mit `class="table"` und `<thead>` werden auf dem Handy automatisch zu Karten:
  `lib/mobile.ts` (`labelTables`, in `AppShell`) schreibt die Spaltenüberschrift als
  `data-label` an jede Zelle, `app.css` zeigt sie vor dem Wert. Die erste Spalte ist der
  Kartentitel, Spalten ohne Überschrift (Knöpfe) stehen rechts. Kreuztabellen bekommen
  zusätzlich `matrix` und scrollen in ihrem Rahmen.
- Raster mit `repeat(auto-fit, minmax(…px, 1fr))` brechen von selbst um; feste mehrspaltige
  Raster (`minmax(0, 2fr) minmax(300px, 1fr)`) brauchen eine `@media (max-width: …)`-Regel
  mit einer Spalte.
- Reiterleisten: einzeilig mit `overflow-x: auto` und `use:showCurrentTab` (aus `lib/mobile.ts`).
- Klickflächen mindestens 44 px hoch (Eingabefelder und Menüpunkte sind es schon).
- Hover-Tooltips zusätzlich per `onpointerdown` bei `pointerType === 'touch'` öffnen.
- Prüfen im Browser bei 360, 390 und 768 px Breite, hell und dunkel: Die Seite darf nicht
  waagerecht scrollen (`document.documentElement.scrollWidth` ≤ Fensterbreite).

Die alten Pfade `#/host-new-1..3` leiten auf `#/hosts/new` um.

**Prototyp-Screens:** `#/host-security` · `#/users` · `#/devices` · `#/access` ·
`#/invite-1..4` (+ `-3m`, `-4m` fürs Handy) · `#/nodes` · `#/stats`, `#/stats-traffic`,
`#/stats-usage`, `#/logs` · `#/settings-integrations`, `#/settings-ca`, `#/settings-notify`,
`#/settings-metrics`, `#/settings-backup` · `#/kit` – jeweils auch unter `#/design/…`,
dort auch die Originale der fertigen Seiten (z. B. `#/design/hosts`).

Alle Seiten außer `#/login` verlangen eine Anmeldung.

## Neue Seite anbinden

1. Seite unter `pages/` anlegen, `AppShell` als Rahmen, Daten über `api` aus `lib/api.ts`.
2. In `routes.ts` unter `pages` eintragen – sie hat dann Vorrang vor dem Prototyp-Screen.
3. Der Prototyp bleibt unter `#/design/<pfad>` als Vorlage erhalten.
4. Texte über `t('…')` schreiben und in `en.json` übersetzen (siehe unten), den Seitentitel
   aus `routes.ts` in `en.api.json`.

## Mehrsprachigkeit (i18n)

Quelle ist Deutsch: Der deutsche Text ist zugleich der Schlüssel (`src/lib/i18n/index.ts`).

```svelte
<script lang="ts">
  import { t } from '../lib/i18n';
</script>
<h2>{t('Gespeichert.')}</h2>
<p>{t('{0} von {1} Geräten', aktiv, max)}</p>
```

- **Übersetzungen:** `src/lib/i18n/en.json` (deutscher Text → Englisch). Fehlt ein Eintrag,
  bleibt der deutsche Text stehen.
- **Texte vom Backend** (API-Fehler, Ereignisse, Metriken, Seitentitel): `en.api.json`, über
  `tApi(text)` – auch mit Platzhaltern („IP-Liste 5 unbekannt“ ↔ „IP-Liste {0} unbekannt“).
  API-Fehler laufen in `lib/api.ts` automatisch durch `tApi`.
- **Sprache:** automatisch nach Browser (`navigator.languages`), einstellbar unter Profil
  (`#/profile`) und auf der Anmeldeseite, gespeichert im Browser. Umschalten lädt die Seite neu – so greifen
  auch Texte in Konstanten. Zahlen, Daten und Ländernamen über `locale` und `Intl`.
- **Prüfung:** `npm run check` ruft `node scripts/i18n.mjs check` auf und meldet feste Texte
  ohne `t()` sowie Schlüssel ohne englische Übersetzung. `npm run i18n -- keys` listet alle
  Schlüssel, `npm run i18n -- transform` packt feste Texte automatisch ein.
- **Pluralformen:** keine angehängten Endungen als Platzhalter (`Tag{1}` mit „e“) – lieber zwei
  Texte: `n === 1 ? t('1 Tag') : t('{0} Tage', n)`.
- **Neue Sprache:** `xx.json` (und `xx.api.json`) anlegen und in `LANGUAGES` eintragen.
- Öffentliche Seiten (Einladung, Verlängern, Statusseite) folgen der Browser-Sprache; die
  Kein-Zugang-Seite von Caddy kommt auf Deutsch bei `Accept-Language: de…` (oder ohne Angabe),
  sonst auf Englisch. Benachrichtigungen haben eine eigene Spracheinstellung
  (`backend/src/tesseract/i18n.py`).
