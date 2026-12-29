# Frontend (Svelte 5 + Vite, without SvelteKit)

[Deutsch](../frontend.md) · **English**

Code version of the **“Caddy Control”** design – one web interface for all Caddy nodes.

There are two kinds of pages:

- **Pages (`pages/`)** – fully connected to the API.
- **Prototype screens (`screens/`)** – 1:1 from the design, with sample data. They appear for all paths that do not have a
  real page yet, with a yellow “Prototype” note, and remain available for reference under `#/design/<path>`.

## Starting

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (forwards /api to the backend on :8000)
npm run build      # static build to dist/
npm run check      # type check with svelte-check, translation check
```

## Structure

```
frontend/src/
  app.css                 design tokens + shared classes (.card, .field, .input, .table …)
  App.svelte              sign-in check, selects page or prototype screen
  routes.ts               real pages (with parameters such as hosts/:id) and prototype screens
  ScreenIndex.svelte      overview of all pages and screens (#/screens)
  lib/
    api.ts                API client, types, display helpers
    session.svelte.ts     sign-in status; back to the sign-in page on 401
    toast.svelte.ts       short feedback messages
    hosts.ts · nodes.ts   helpers for hosts and applying to nodes
    router.svelte.ts      small hash router (#/hosts …), no dependency
    dc.svelte.ts          bridge for the adopted screen logic (see below)
    icons.ts              line icons as SVG paths
    components/           reusable building blocks (idiomatic Svelte 5, TypeScript),
                          including ColumnChart, BarList, WorldMap (Natural Earth 1:110m,
                          public domain, via world-atlas; only loaded when shown)
  pages/                  real pages: Login, Overview, Hosts, HostWizard, HostHistory, HostSecurity,
                          Certificates, Nodes, Users, Devices, Access, Settings…, Audit, Enroll …
  screens/                30 prototype screens from the canvas
```

### Components (`frontend/src/lib/components`)

| Component | Purpose | Important props |
|---|---|---|
| `Sidebar` | main navigation | `active` |
| `Button` | button or link | `variant` (primary/secondary/ghost/danger), `size`, `icon`, `label`, `href`, `disabled`, `onClick` |
| `StatusPill` | status label | `tone` (ok/warn/bad/mtls/neutral), `label`, `dot` |
| `AccessChip` | group/person/device in grants | `kind`, `label`, `removable`, `onRemove` |
| `SegmentedControl` | filter switch | `options`, `bind:selected`, `onChange` |
| `RangeBar` | period of a statistics page: fixed ranges, custom range as a chip, back, zoom out (#51) | `tv` (`TimeView` from `lib/timeview.svelte.ts`), `labels` |
| `LineChart` · `ColumnChart` | history charts; select a range by dragging (`lib/brush.svelte.ts`), click on point/bar | `buckets`, `series`, `label`, `onselect(from, to)`, `onpick(bucket)` |
| `Toggle` | switch with description | `label`, `description`, `bind:checked` |
| `TextField` | input field with hint/error | `label`, `bind:value`, `hint`, `error`, `mono` |
| `SelectField` | select field | `label`, `options`, `bind:value` |
| `StatCard` | key figure | `label`, `value`, `sub`, `tone`, `subTone` |
| `EventItem` | line in the event feed | `time`, `title`, `detail`, `tone` |
| `Alert` | notice banner | `tone` (info/ok/warn/bad), `title`, `text`, `actionLabel`, `actionHref` |
| `NodeCard` | node with status | `nodeName`, `location`, `caddy`, `hosts`, `seen`, `status` |
| `EmptyState` | empty state | `icon`, `title`, `text`, `actionLabel`, `actionHref` |
| `ConfirmDialog` | confirmation by typing | `title`, `text`, `word`, `confirmLabel`, `onConfirm`, `onCancel` |
| `PageHeader` | page header with actions | `title`, `subtitle`, `crumb`, `primaryLabel`, `secondaryLabel` … |
| `AppShell` | page frame with sidebar (narrow: top bar with menu button) | `active`, content as children |
| `HostForm` | fields of a host (domain, node, target, options) | `bind:value`, `nodes`, `compact` |
| `CheckList` | result of the preliminary checks | `checks`, `busy` |
| `Toasts` | feedback at the bottom right (once in `App.svelte`) | – |

You can see them all together under **`#/kit`**.

```svelte
<script lang="ts">
  import { Button, StatusPill } from './lib/components';
</script>

<StatusPill tone="warn" label={t('lokal geändert')} />
<Button variant="primary" icon="plus" label={t('Host anlegen')} href="#/hosts/new" />
```

### Screens (`frontend/src/screens`)

The screens were taken over automatically from the canvas and look exactly like they did there. They already use
`Sidebar`, but their styling is still inline and their logic is still in a class `Component` with `renderVals()`.
`lib/dc.svelte.ts` makes this class reactive (`this.setState` → redraw).

When turning one into a page:

1. Replace recurring parts with the components (buttons, pills, cards …).
2. Move the data from `renderVals()` to `$state`/`$derived` or fetch it from the controller API.
3. Then remove the class and `useDC`.

## Routes

`routes.ts` contains all real pages. The most important ones: `#/login` · `#/` overview · `#/hosts` · `#/hosts/new` ·
`#/hosts/:id` (edit, tab General) · `#/hosts/:id/access` · `#/hosts/:id/security` · `#/hosts/:id/history` · `#/settings` ·
`#/audit`

The host pages share the header `HostHeader` (domain, status, active switch, tabs). The person pages
`#/users/:id/locations` (locations, 1.42) and `#/users/:id/stats` (statistics, 1.43) share `PersonHeader`; `#/users/:id` is
still the user list with a side panel and the same tabs. The statistics view `PersonStatsView` is also used by “My access”
(`/stats/me`).

**Colour scheme:** all colours come from the tokens in `app.css`. Light applies with `prefers-color-scheme: light` or
`<html data-theme="light">`; `lib/theme.svelte.ts` sets `data-theme` according to the choice in the profile. New components
only use tokens, no fixed colours (exception: chart colours).

**Phone and tablet:** two breakpoints – below **820 px** a top bar with a menu button replaces the sidebar (`AppShell`), up
to **640 px** the phone rules apply. For new pages:

- Tables with `class="table"` and `<thead>` automatically become cards on phones: `lib/mobile.ts` (`labelTables`, in
  `AppShell`) writes the column heading to every cell as `data-label`, and `app.css` shows it before the value. The first
  column is the card title; columns without a heading (buttons) are on the right. Cross tables additionally get `matrix` and
  scroll within their frame.
- Grids with `repeat(auto-fit, minmax(…px, 1fr))` wrap by themselves; fixed multi-column grids
  (`minmax(0, 2fr) minmax(300px, 1fr)`) need an `@media (max-width: …)` rule with one column.
- Tab bars: single line with `overflow-x: auto` and `use:showCurrentTab` (from `lib/mobile.ts`).
- Touch targets at least 44 px high (input fields and menu items already are).
- Also open hover tooltips via `onpointerdown` with `pointerType === 'touch'`.
- Check in the browser at 360, 390 and 768 px width, light and dark: the page must not scroll horizontally
  (`document.documentElement.scrollWidth` ≤ window width).

The old paths `#/host-new-1..3` redirect to `#/hosts/new`. The originals of the finished pages are still available under
`#/design/…` (e.g. `#/design/hosts`).

All pages except the sign-in page and the public pages (invitation, renewal, setup link, host sign-in, status page) require
signing in.

## Connecting a new page

1. Create the page under `pages/`, with `AppShell` as the frame and data via `api` from `lib/api.ts`.
2. Add it in `routes.ts` under `pages` – it then takes precedence over the prototype screen.
3. The prototype remains available as a template under `#/design/<path>`.
4. Write texts with `t('…')` and translate them in `en.json` (see below), the page title from `routes.ts` in
   `en.api.json`.

## Languages (i18n)

The source is German: the German text is also the key (`src/lib/i18n/index.ts`).

```svelte
<script lang="ts">
  import { t } from '../lib/i18n';
</script>
<h2>{t('Gespeichert.')}</h2>
<p>{t('{0} von {1} Geräten', active, max)}</p>
```

- **Translations:** `src/lib/i18n/en.json` (German text → English). If an entry is missing, the German text stays.
- **Texts from the backend** (API errors, events, metrics, page titles): `en.api.json`, via `tApi(text)` – also with
  placeholders (“IP-Liste 5 unbekannt” ↔ “IP-Liste {0} unbekannt”). API errors automatically go through `tApi` in
  `lib/api.ts`.
- **Language:** automatically by browser (`navigator.languages`), adjustable under Profile (`#/profile`) and on the sign-in
  page, stored in the browser. Switching reloads the page so that texts in constants change too. Numbers, dates and country
  names via `locale` and `Intl`.
- **Check:** `npm run check` calls `node scripts/i18n.mjs check` and reports fixed texts without `t()` and keys without an
  English translation. `npm run i18n -- keys` lists all keys, `npm run i18n -- transform` wraps fixed texts automatically.
- **Plurals:** no appended endings as placeholders (`Tag{1}` with “e”) – better two texts:
  `n === 1 ? t('1 Tag') : t('{0} Tage', n)`.
- **New language:** create `xx.json` (and `xx.api.json`) and add it to `LANGUAGES`.
- Public pages (invitation, renewal, status page) follow the browser language; Caddy's “No access” page is German with
  `Accept-Language: de…` (or without the header), otherwise English. Notifications have their own language setting
  (`backend/src/tesseract/i18n.py`).
