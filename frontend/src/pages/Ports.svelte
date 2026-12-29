<script lang="ts">
  // Port-Übersicht (#71): Welche Ports sind auf welchem Server vergeben?
  import { t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import Button from '../lib/components/Button.svelte';
  import EmptyState from '../lib/components/EmptyState.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import StatusPill from '../lib/components/StatusPill.svelte';
  import { api, type NodeInfo } from '../lib/api';
  import { hostHref } from '../lib/permissions';
  import { session } from '../lib/session.svelte';
  import { toasts } from '../lib/toast.svelte';

  interface Use {
    kind: 'host' | 'docker' | 'manual';
    label: string;
    node: string | null;
    host_id: number | null;
    state: 'active' | 'off' | 'draft';
    id: string | null;
  }
  interface Server {
    key: string;
    address: string;
    node_id: number | null;
    node: string | null;
    names: string[];
    ports: { port: number; uses: Use[] }[];
  }

  let servers = $state<Server[]>([]);
  let dockerNodes = $state<string[]>([]);
  let nodes = $state<NodeInfo[]>([]);
  let loaded = $state(false);
  let error = $state('');
  let query = $state('');

  const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

  async function load() {
    try {
      const [r, n] = await Promise.all([
        api.get<{ servers: Server[]; docker_nodes: string[] }>('/ports'),
        api.get<NodeInfo[]>('/nodes')
      ]);
      servers = r.servers;
      dockerNodes = r.docker_nodes;
      nodes = n;
      nodeId ||= (n.find((x) => x.kind === 'local') ?? n[0])?.id ?? 0;
      error = '';
    } catch (e) {
      error = message(e);
    } finally {
      loaded = true;
    }
  }

  // Ziel für Vorschlag und Reservierung
  let address = $state('');
  let nodeId = $state(0);
  let start = $state(8000);
  let end = $state(8999);
  let busy = $state('');
  let result = $state<{ port: number | null; checked: boolean; skipped: number[] } | null>(null);
  let formError = $state('');
  let newPort = $state<number | null>(null);
  let note = $state('');

  load();

  async function suggest(e: SubmitEvent) {
    e.preventDefault();
    busy = 'suggest';
    result = null;
    formError = '';
    try {
      result = await api.post('/ports/suggest', { address, node_id: nodeId || null, start: Number(start), end: Number(end) });
      if (result?.port) newPort = result.port;
    } catch (err) {
      formError = message(err);
    } finally {
      busy = '';
    }
  }

  async function reserve(e: SubmitEvent) {
    e.preventDefault();
    busy = 'reserve';
    formError = '';
    try {
      await api.post('/ports/reservations', { address, node_id: nodeId || null, port: Number(newPort), note });
      toasts.show('ok', t('Port {0} reserviert.', newPort ?? ''));
      note = '';
      newPort = null;
      result = null;
      await load();
    } catch (err) {
      formError = message(err);
    } finally {
      busy = '';
    }
  }

  async function release(u: Use) {
    try {
      await api.del(`/ports/reservations/${u.id}`);
      await load();
    } catch (e) {
      toasts.show('bad', message(e));
    }
  }

  async function copy(port: number) {
    try {
      await navigator.clipboard.writeText(String(port));
      toasts.show('ok', t('Kopiert.'));
    } catch {
      toasts.show('bad', t('Kopieren hat nicht geklappt.'));
    }
  }

  const portQuery = $derived(/^\d+$/.test(query.trim()));
  const matches = $derived.by(() => {
    const q = query.trim().toLowerCase();
    if (!q) return servers;
    const num = /^\d+$/.test(q);
    return servers
      .map((s) => ({
        ...s,
        ports:
          !num && [s.address, ...s.names].some((n) => n.includes(q))
            ? s.ports
            : s.ports.filter((p) => (num ? String(p.port) === q : p.uses.some((u) => u.label.toLowerCase().includes(q))))
      }))
      .filter((s) => s.ports.length);
  });
</script>

<AppShell active="hosts">
  <PageHeader
    crumb={t('Proxy-Hosts')}
    crumbHref="#/hosts"
    title={t('Ports')}
    subtitle={t('Welche Ports auf welchem Server vergeben sind.')}
  />

  {#if error}<Alert tone="bad" title={t('Ports konnten nicht geladen werden')} text={error} />{/if}

  <Alert
    tone="info"
    title={t('Was Tesseract weiß')}
    text={t('Die Liste kennt die Ziele deiner Hosts und reservierte Ports. {0} Andere Programme auf dem Server sieht Tesseract nicht.',
      dockerNodes.length
        ? t('Dazu kommen veröffentlichte Docker-Ports auf: {0}.', dockerNodes.join(', '))
        : t('Docker-Ports kommen dazu, wenn die Docker-Anbindung unter Einstellungen › Integrationen aktiv ist.'))}
  />

  {#if session.isAdmin}
    <section class="card" aria-labelledby="free-title">
      <h2 id="free-title">{t('Freien Port finden')}</h2>
      <form class="form" onsubmit={suggest}>
        <label class="field wide">
          {t('Server')}
          <input class="input mono" required list="servers" placeholder="10.0.1.20" autocomplete="off" bind:value={address} />
          <datalist id="servers">{#each [...new Set(servers.map((s) => s.address))] as a (a)}<option value={a}></option>{/each}</datalist>
        </label>
        <label class="field">
          {t('Vom Node')}
          <select class="input" bind:value={nodeId}>{#each nodes as n (n.id)}<option value={n.id}>{n.name}</option>{/each}</select>
        </label>
        <label class="field">{t('Von Port')}<input class="input" type="number" min="1" max="65535" required bind:value={start} /></label>
        <label class="field">{t('Bis Port')}<input class="input" type="number" min="1" max="65535" required bind:value={end} /></label>
        <Button type="submit" label={busy === 'suggest' ? t('Prüft …') : t('Vorschlagen')} disabled={!!busy} />
      </form>
      {#if formError}<p class="field-error" role="alert">{formError}</p>{/if}
      {#if result}
        <div class="result" role="status">
          {#if result.port}
            <span class="mono big">{result.port}</span>
            <Button variant="secondary" size="sm" label={t('Kopieren')} onClick={() => result?.port && copy(result.port)} />
            <span class="muted small">
              {result.checked
                ? t('In Tesseract nicht vergeben, und am Server antwortet dort nichts.')
                : t('In Tesseract nicht vergeben. Ob am Server schon etwas läuft, ließ sich nicht prüfen.')}
              {#if result.skipped.length}{t('Übersprungen, weil dort etwas antwortet: {0}.', result.skipped.join(', '))}{/if}
            </span>
          {:else}
            <span>{t('In diesem Bereich ist kein Port frei.')}</span>
          {/if}
        </div>
      {/if}
      <form class="form" onsubmit={reserve}>
        <label class="field">{t('Port reservieren')}<input class="input" type="number" min="1" max="65535" required bind:value={newPort} /></label>
        <label class="field wide">{t('Wofür?')}<input class="input" required maxlength="100" placeholder={t('z. B. Datenbank')} bind:value={note} /></label>
        <Button type="submit" variant="secondary" label={t('Reservieren')} disabled={!!busy || !address.trim()} />
      </form>
    </section>
  {/if}

  <label class="search">
    <Icon name="search" size={16} strokeWidth={2} />
    <span class="visually-hidden">{t('Ports durchsuchen')}</span>
    <input type="search" placeholder={t('Port, Server oder Host suchen')} bind:value={query} />
  </label>

  {#if loaded && !servers.length && !error}
    <EmptyState icon="hosts" title={t('Noch keine Ports vergeben')} text={t('Sobald du Hosts anlegst oder Ports reservierst, stehen sie hier nach Server geordnet.')} />
  {/if}
  {#each matches as s (s.key)}
    <section class="card server" aria-label={s.address}>
      <div class="row">
        <h2 class="mono">{s.address}</h2>
        {#if s.node}<span class="muted small">{t('auf {0}', s.node)}</span>{/if}
        {#if s.names.length}<span class="muted small mono">{s.names.join(', ')}</span>{/if}
        <span class="spacer"></span>
        <span class="muted small">{t('{0} Port(s)', s.ports.length)}</span>
      </div>
      <ul>
        {#each s.ports as p (p.port)}
          <li>
            <span class="mono port">{p.port}</span>
            <ul class="uses">
              {#each p.uses as u, i (i)}
                <li class:off={u.state !== 'active'}>
                  {#if u.host_id}
                    <a class="mono" href={hostHref(session.role, u.host_id)}>{u.label}</a>
                  {:else}
                    <span>{u.label}</span>
                  {/if}
                  {#if u.kind === 'docker'}<StatusPill tone="neutral" label={t('Container')} />{/if}
                  {#if u.kind === 'manual'}
                    <StatusPill tone="neutral" label={t('reserviert')} />
                    {#if session.isAdmin}<Button variant="ghost" size="sm" label={t('Freigeben')} onClick={() => release(u)} />{/if}
                  {/if}
                  {#if u.state === 'off'}<StatusPill tone="neutral" label={t('deaktiviert')} />{/if}
                  {#if u.state === 'draft'}<StatusPill tone="warn" label={t('Entwurf')} />{/if}
                  {#if u.node && !s.node}<span class="muted small">{u.node}</span>{/if}
                </li>
              {/each}
            </ul>
          </li>
        {/each}
      </ul>
    </section>
  {:else}
    {#if servers.length}<p class="muted">{t('Keine Treffer.')} {portQuery ? t('Port {0} ist in Tesseract nirgends vergeben.', query.trim()) : ''}</p>{/if}
  {/each}
</AppShell>

<style>
  h2 {
    margin: 0;
    font-size: 15px;
  }
  .small {
    font-size: 13px;
  }
  .form {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: 12px;
  }
  .form .field {
    flex: 1 1 120px;
    min-width: 0;
  }
  .form .wide {
    flex: 3 1 220px;
  }
  .result {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    padding: 12px 14px;
    border-radius: var(--radius);
    background: var(--surface-raised);
  }
  .big {
    font-size: 20px;
    font-weight: 600;
  }
  .search {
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
  .search:focus-within {
    border-color: var(--accent);
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .server > ul > li {
    display: flex;
    gap: 16px;
    padding: 8px 0;
    border-top: 1px solid var(--border);
  }
  .port {
    width: 56px;
    flex-shrink: 0;
    font-weight: 600;
    line-height: 26px;
  }
  .uses {
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .uses li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px 10px;
    min-height: 26px;
    overflow-wrap: anywhere;
  }
  .uses a {
    color: var(--text);
    font-size: 13px;
  }
  .off a {
    color: var(--text-muted);
  }
</style>
