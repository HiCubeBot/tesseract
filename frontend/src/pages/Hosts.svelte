<script lang="ts">
  import { locale, t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import { session } from '../lib/session.svelte';
  import { hostHref } from '../lib/permissions';
  import SegmentedControl from '../lib/components/SegmentedControl.svelte';
  import StatusPill from '../lib/components/StatusPill.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import EmptyState from '../lib/components/EmptyState.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import OpenHost from '../lib/components/OpenHost.svelte';
  import Switch from '../lib/components/Switch.svelte';
  import Sparkline from '../lib/components/Sparkline.svelte';
  import Button from '../lib/components/Button.svelte';
  import MaintenanceDialog from '../lib/components/MaintenanceDialog.svelte';
  import { api, type Host, type MaintenanceApplied, type NodeInfo } from '../lib/api';
  import { maintenanceState } from '../lib/maintenance';
  import { toasts } from '../lib/toast.svelte';
  import SortHeader from '../lib/components/SortHeader.svelte';
  import { firstDir, loadSort, saveSort, sortHosts, type SortKey } from '../lib/hostSort';
  import { accessLabel, hostStatus, protectionLabel, setEnabled, upstreamLabel } from '../lib/hosts';

  let hosts = $state<Host[]>([]);
  let nodes = $state<NodeInfo[]>([]);
  let loaded = $state(false);
  let loadError = $state('');
  let filter = $state(0);
  let query = $state('');
  let nodeFilter = $state(0);
  let toggling = $state<number | null>(null);

  async function load() {
    try {
      [hosts, nodes] = await Promise.all([api.get<Host[]>('/hosts'), api.get<NodeInfo[]>('/nodes')]);
      loadError = '';
    } catch (e) {
      loadError = e instanceof Error ? e.message : String(e);
    } finally {
      loaded = true;
    }
  }
  load();

  // Anfragen der letzten 24 Stunden je Domain (stündlich) – Fehler bleiben still
  let activity = $state<Record<string, { total: number; hourly: number[] }>>({});
  api
    .get<{ hosts: Record<string, { total: number; hourly: number[] }> }>('/stats/activity')
    .then((r) => (activity = r.hosts))
    .catch(() => {});

  // Nicht erreichbare Dienste laut Uptime-Monitor (Rolle „Eigene Dienste“ sieht ihn nicht)
  let downIds = $state<Set<number>>(new Set());
  if (session.role !== 'own') {
    api
      .get<{ hosts: { id: number; status: string }[] }>('/monitor?days=1')
      .then((r) => (downIds = new Set(r.hosts.filter((h) => h.status === 'down').map((h) => h.id))))
      .catch(() => {});
  }

  let sort = $state(loadSort());
  const COLUMNS: [SortKey, string][] = [
    ['domain', t('Domain')],
    ['target', t('Ziel')],
    ['node', t('Node')],
    ['access', t('Zugriff')],
    ['requests', t('Anfragen · 24 h')],
    ['status', t('Status')]
  ];
  const title = (key: SortKey) => COLUMNS.find(([k]) => k === key)?.[1] ?? '';
  const dirOf = (key: SortKey) => (sort.key === key ? sort.dir : null);

  function sortBy(key: SortKey) {
    if (sort.key === key) flip();
    else sort = { key, dir: firstDir(key) };
    saveSort(sort);
  }
  function flip() {
    sort = { key: sort.key, dir: sort.dir === 'asc' ? 'desc' : 'asc' };
    saveSort(sort);
  }

  async function toggle(h: Host, enabled: boolean) {
    toggling = h.id;
    const updated = await setEnabled(h, enabled);
    if (updated) hosts = hosts.map((x) => (x.id === updated.id ? updated : x));
    toggling = null;
  }

  // Mehrere Hosts auswählen (Wartung für alle auf einmal)
  let selected = $state<number[]>([]);
  let maintenanceFor = $state<Host[] | null>(null);
  let ending = $state(false);
  const picked = $derived(hosts.filter((h) => selected.includes(h.id)));

  function pick(id: number, on: boolean) {
    selected = on ? [...selected, id] : selected.filter((x) => x !== id);
  }

  async function endMaintenance() {
    ending = true;
    try {
      const r = await api.post<MaintenanceApplied>('/maintenance/hosts/end', { host_ids: selected });
      toasts.show('ok', t('Wartung für {0} Host(s) beendet.', r.hosts.length));
      if (r.errors.length) toasts.show('warn', t('Nicht übertragen: {0}', r.errors.join('; ')), 12000);
      selected = [];
      await load();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      ending = false;
    }
  }

  const counts = $derived({
    all: hosts.length,
    live: hosts.filter((h) => !h.draft && h.enabled).length,
    off: hosts.filter((h) => !h.draft && !h.enabled).length,
    draft: hosts.filter((h) => h.draft).length,
    mtls: hosts.filter((h) => h.access === 'mtls').length
  });

  const matching = $derived(
    hosts.filter((h) => {
      if (filter === 1 && (h.draft || !h.enabled)) return false;
      if (filter === 2 && h.access !== 'mtls') return false;
      if (filter === 3 && (h.draft || h.enabled)) return false;
      if (filter === 4 && !h.draft) return false;
      if (nodeFilter && h.node.id !== nodeFilter) return false;
      const q = query.trim().toLowerCase();
      return !q || h.domain.includes(q) || upstreamLabel(h).includes(q) || h.notes.some((n) => n.toLowerCase().includes(q));
    })
  );
  const visible = $derived(
    sortHosts(matching, sort, { requests: (h) => activity[h.domain]?.total ?? 0, down: (h) => downIds.has(h.id) })
  );
</script>

<AppShell active="hosts">
  <PageHeader
    title={t('Proxy-Hosts')}
    subtitle={t('Öffentlich mit Let\'s Encrypt – oder nur für freigegebene Geräte (mTLS).')}
    primaryLabel={session.isAdmin ? t('Host anlegen') : undefined}
    primaryHref={session.isAdmin ? '#/hosts/new' : undefined}
    secondaryLabel={session.role === 'own' ? undefined : t('Ports')}
    secondaryHref="#/hosts/ports"
  />

  {#if loadError}<Alert tone="bad" title={t('Hosts konnten nicht geladen werden')} text={loadError} />{/if}

  <div class="row">
    <SegmentedControl
      groupLabel={t('Status filtern')}
      options={[
        t('Alle · {0}', counts.all),
        t('Aktiv · {0}', counts.live),
        t('mTLS · {0}', counts.mtls),
        t('Deaktiviert · {0}', counts.off),
        t('Entwürfe · {0}', counts.draft)
      ]}
      bind:selected={filter}
    />
    <label class="search">
      <Icon name="search" size={16} strokeWidth={2} />
      <span class="visually-hidden">{t('Hosts durchsuchen')}</span>
      <input type="search" placeholder={t('Domain, Ziel oder Notiz suchen')} bind:value={query} />
    </label>
    {#if nodes.length > 1}
      <label class="field inline">
        {t('Node')}
        <select class="input" bind:value={nodeFilter}>
          <option value={0}>{t('Alle Nodes')}</option>
          {#each nodes as n (n.id)}<option value={n.id}>{n.name}</option>{/each}
        </select>
      </label>
    {/if}
  </div>

  <!-- Handy: Dort sind die Spaltenköpfe nicht zu sehen -->
  <div class="sort-mobile">
    <label class="field inline">
      {t('Sortieren nach')}
      <select class="input" value={sort.key} onchange={(e) => sortBy(e.currentTarget.value as SortKey)}>
        {#each COLUMNS as [key, label] (key)}<option value={key}>{label}</option>{/each}
      </select>
    </label>
    <Button variant="secondary" label={sort.dir === 'asc' ? t('Aufsteigend') : t('Absteigend')} onClick={flip} />
  </div>

  {#if selected.length && session.isAdmin}
    <div class="bulk" role="region" aria-label={t('Auswahl')}>
      <span>{t('{0} ausgewählt', selected.length)}</span>
      <span class="spacer"></span>
      <Button size="sm" label={t('Wartung')} onClick={() => (maintenanceFor = picked)} />
      {#if picked.some((h) => h.maintenance)}
        <Button variant="secondary" size="sm" label={ending ? t('Beendet …') : t('Wartung beenden')} disabled={ending} onClick={endMaintenance} />
      {/if}
      <Button variant="ghost" size="sm" label={t('Auswahl aufheben')} onClick={() => (selected = [])} />
    </div>
  {/if}

  <section aria-label={t('Host-Liste')}>
    {#if loaded && hosts.length === 0}
      <EmptyState
        icon="hosts"
        title={t('Noch keine Hosts')}
        text={t('Lege den ersten Proxy-Host an – Caddy holt das Zertifikat automatisch.')}
        actionLabel={session.isAdmin ? t('Host anlegen') : undefined}
        actionHref={session.isAdmin ? '#/hosts/new' : undefined}
      />
    {:else}
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              {#if session.isAdmin}
                <th scope="col" class="pick">
                  <input
                    type="checkbox"
                    aria-label={t('Alle sichtbaren auswählen')}
                    checked={visible.length > 0 && visible.every((h) => selected.includes(h.id))}
                    onchange={(e) => (selected = e.currentTarget.checked ? [...new Set([...selected, ...visible.map((h) => h.id)])] : selected.filter((id) => !visible.some((h) => h.id === id)))}
                  />
                </th>
              {/if}
              <SortHeader label={title('domain')} dir={dirOf('domain')} onSort={() => sortBy('domain')} />
              <SortHeader label={title('target')} dir={dirOf('target')} onSort={() => sortBy('target')} />
              <SortHeader label={title('node')} dir={dirOf('node')} onSort={() => sortBy('node')} />
              <SortHeader label={title('access')} dir={dirOf('access')} onSort={() => sortBy('access')} />
              <th scope="col">{t('Schutz')}</th>
              <SortHeader label={title('requests')} dir={dirOf('requests')} onSort={() => sortBy('requests')} end />
              <SortHeader label={title('status')} dir={dirOf('status')} onSort={() => sortBy('status')} />
              <th scope="col"><span class="visually-hidden">{t('Aktiv')}</span></th>
            </tr>
          </thead>
          <tbody>
            {#each visible as h (h.id)}
              {@const st = hostStatus(h)}
              {@const ms = maintenanceState(h)}
              <tr class:off={!h.draft && !h.enabled}>
                {#if session.isAdmin}
                  <td class="pick">
                    <input type="checkbox" aria-label={t('{0} auswählen', h.domain)} checked={selected.includes(h.id)} onchange={(e) => pick(h.id, e.currentTarget.checked)} />
                  </td>
                {/if}
                <td>
                  <a class="mono domain" href={hostHref(session.role, h.id)}>{h.domain}</a>
                  <OpenHost host={h} />
                  {#if h.notes.length}<span class="note" role="img" title={h.notes.join('\n')} aria-label={t('Notizen: {0}', h.notes.join('; '))}><Icon name="note" size={14} /></span>{/if}
                  {#if h.source === 'docker'}<span class="src" title={t('aus den Docker-Labels von {0}', h.source_ref?.split(':').slice(1).join(':'))}>{t('Docker')}</span>{/if}
                </td>
                <td class="mono muted small">{upstreamLabel(h)}</td>
                <td class="muted">{h.node.name}</td>
                <td>
                  {#if h.internal}
                    <span class="access internal"><Icon name="server" size={13} strokeWidth={2.2} />{t('Intern{0}', h.access === 'mtls' ? t(' + mTLS') : '')}</span>
                  {:else if h.access === 'mtls'}
                    <span class="access mtls"><Icon name="lock" size={13} strokeWidth={2.2} />{t('mTLS')}</span>
                  {:else}
                    <span class="access"><Icon name="globe" size={13} strokeWidth={2.2} />{t('Öffentlich')}</span>
                  {/if}
                  <span class="muted tiny block">{accessLabel(h)}</span>
                </td>
                <td class="small nowrap">
                  {#if session.isAdmin}
                    <a class="plain" href={`#/hosts/${h.id}/security`}>{protectionLabel(h)}</a>
                  {:else}
                    {protectionLabel(h)}
                  {/if}
                </td>
                <td class="activity">
                  {#if activity[h.domain]}
                    {@const a = activity[h.domain]}
                    <a class="plain act" href={`#/hosts/${h.id}/stats`} title={t('Statistik öffnen')}>
                      <span class="num-val">{a.total.toLocaleString(locale)}</span>
                      <Sparkline values={a.hourly} label={t('Anfragen der letzten 24 Stunden: {0}', a.total)} />
                    </a>
                  {:else}
                    <span class="muted num-val">0</span>
                  {/if}
                </td>
                <td>
                  <span class="pills">
                    {#if downIds.has(h.id) && !h.draft && h.enabled && !h.maintenance_active}
                      <StatusPill tone="bad" label={t('nicht erreichbar')} />
                    {:else}
                      <StatusPill tone={st.tone} label={st.label} />
                    {/if}
                    {#if ms}<span title={ms.title}><StatusPill tone={ms.tone} label={ms.label} /></span>{/if}
                  </span>
                </td>
                <td class="switch-cell">
                  {#if !h.draft && session.isAdmin}
                    <Switch
                      checked={h.enabled}
                      disabled={toggling !== null}
                      label={h.enabled ? `${h.domain} deaktivieren` : `${h.domain} aktivieren`}
                      onChange={(on) => toggle(h, on)}
                    />
                  {/if}
                </td>
              </tr>
            {:else}
              <tr><td colspan={session.isAdmin ? 9 : 8} class="muted">{t('Keine Treffer.')}</td></tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  </section>
  {#if maintenanceFor}
    <MaintenanceDialog
      hosts={maintenanceFor}
      onDone={() => ((selected = []), load())}
      onClose={() => (maintenanceFor = null)}
    />
  {/if}
</AppShell>

<style>
  .bulk {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 10px;
    padding: 10px 14px;
    border-radius: var(--radius-lg);
    border: 1px solid var(--accent);
    background: var(--surface);
    font-size: 14px;
  }
  .pick {
    width: 36px;
    padding-right: 0;
  }
  .pick input {
    width: 18px;
    height: 18px;
    margin: 0;
    accent-color: var(--accent);
  }
  .pills {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 4px;
  }
  .search {
    flex: 1 1 240px;
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 44px;
    padding: 0 12px;
    border-radius: var(--radius);
    background: var(--surface);
    border: 1px solid var(--border-input);
    color: var(--text-muted);
  }
  .search input {
    flex: 1;
    min-width: 0;
    border: none;
    outline: none;
    background: transparent;
    color: var(--text);
    font: inherit;
  }
  .sort-mobile {
    display: none;
  }
  @media (max-width: 640px) {
    .sort-mobile {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .sort-mobile .field {
      flex: 1;
      min-width: 0;
    }
    .sort-mobile select {
      flex: 1;
      min-width: 0;
    }
  }
  .inline {
    flex-direction: row;
    align-items: center;
    gap: 8px;
  }
  .domain {
    color: var(--text);
    font-weight: 500;
    text-decoration: none;
  }
  .note {
    display: inline-flex;
    vertical-align: middle;
    color: var(--text-muted);
  }
  .src {
    margin-left: 8px;
    padding: 2px 7px;
    border-radius: var(--radius-pill);
    background: var(--surface-raised);
    color: var(--text-muted);
    font-size: 11px;
    font-weight: 600;
    vertical-align: middle;
  }
  .domain:hover {
    text-decoration: underline;
  }
  tr.off td:not(.switch-cell) {
    opacity: 0.55;
  }
  .switch-cell {
    width: 1%;
    text-align: right;
  }
  .small {
    font-size: 13px;
  }
  .tiny {
    font-size: 11px;
  }
  .nowrap {
    white-space: nowrap;
  }
  .plain {
    color: var(--text-soft);
    text-decoration: none;
  }
  .plain:hover {
    text-decoration: underline;
  }
  .block {
    display: block;
    margin-top: 4px;
  }
  .access.internal {
    color: var(--warn-text);
    background: var(--warn-soft);
  }
  .access.mtls {
    color: var(--accent-text);
    background: rgba(139, 124, 246, 0.16);
  }
  .access {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    font-size: 12px;
    font-weight: 600;
    white-space: nowrap;
    color: var(--ok-text);
    background: var(--ok-soft);
  }
  .activity {
    text-align: right;
  }
  .act {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    text-decoration: none;
  }
  .num-val {
    font-variant-numeric: tabular-nums;
    min-width: 48px;
    text-align: right;
  }
</style>
