<script lang="ts">
  import { showCurrentTab } from '../mobile';
  import { t } from '../i18n';
  // Kopf der Host-Seiten: Domain, Status, Aktiv-Schalter und Tabs
  // (Allgemein · Zugriff · Sicherheit · Statistik · Verlauf)
  import StatusPill from './StatusPill.svelte';
  import OpenHost from './OpenHost.svelte';
  import Switch from './Switch.svelte';
  import Button from './Button.svelte';
  import MaintenanceDialog from './MaintenanceDialog.svelte';
  import { api, type Host, type MaintenanceApplied } from '../api';
  import { formatWhen, maintenanceState } from '../maintenance';
  import { toasts } from '../toast.svelte';
  import { hostStatus, setEnabled, type HostTab } from '../hosts';
  import { session } from '../session.svelte';

  interface Props {
    hostId: number;
    host: Host | null;
    tab: HostTab;
    /** ungespeicherte Änderungen – Tab-Wechsel fragt dann nach */
    dirty?: boolean;
    /** nach dem Ein-/Ausschalten: der aktualisierte Host */
    onChange?: (host: Host) => void;
  }

  let { hostId, host, tab, dirty = false, onChange }: Props = $props();
  let busy = $state(false);

  const allTabs: { id: HostTab; label: string; path: string }[] = [
    { id: 'general', label: t('Allgemein'), path: '' },
    { id: 'access', label: t('Zugriff'), path: '/access' },
    { id: 'security', label: t('Sicherheit'), path: '/security' },
    { id: 'stats', label: t('Statistik'), path: '/stats' },
    { id: 'history', label: t('Verlauf'), path: '/history' }
  ];
  // Personen per Zertifikat (Lesen, Eigene Dienste): nur Statistik und Verlauf
  const tabs = $derived(session.isAdmin ? allTabs : allTabs.filter((x) => x.id === 'stats' || x.id === 'history'));

  function leave(e: MouseEvent) {
    if (dirty && !confirm(t('Es gibt ungespeicherte Änderungen. Trotzdem wechseln und verwerfen?'))) e.preventDefault();
  }

  async function toggle(enabled: boolean) {
    if (!host) return;
    busy = true;
    try {
      const updated = await setEnabled(host, enabled);
      if (updated) onChange?.(updated);
    } finally {
      busy = false;
    }
  }

  const st = $derived(host ? hostStatus(host) : null);

  // Wartungsmodus (#48)
  let maintenanceOpen = $state(false);
  const maint = $derived(host ? maintenanceState(host) : null);

  async function reload() {
    if (!host) return;
    onChange?.(await api.get<Host>(`/hosts/${host.id}`));
  }

  async function endMaintenance() {
    if (!host) return;
    busy = true;
    try {
      const r = await api.del<MaintenanceApplied>(`/hosts/${host.id}/maintenance`);
      toasts.show('ok', host.maintenance_active ? t('Wartung beendet.') : t('Geplante Wartung abgesagt.'));
      if (r?.errors?.length) toasts.show('warn', t('Nicht übertragen: {0}', r.errors.join('; ')), 12000);
      await reload();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      busy = false;
    }
  }
</script>

<header class="head">
  <a href="#/hosts" class="crumb" onclick={leave}>{t('← Proxy-Hosts')}</a>
  <div class="title-row">
    <h1 class="mono">{host?.domain ?? '…'}</h1>
    {#if host}<OpenHost {host} />{/if}
    {#if st}<StatusPill tone={st.tone} label={st.label} />{/if}
    {#if maint}<StatusPill tone={maint.tone} label={maint.label} />{/if}
    <span class="spacer"></span>
    {#if host && !host.draft && session.isAdmin}
      <Button variant="secondary" size="sm" label={host.maintenance ? t('Wartung bearbeiten') : t('Wartung')} disabled={busy} onClick={() => (maintenanceOpen = true)} />
      <span class="enabled">
        <span class="muted small">{host.enabled ? t('Aktiv') : t('Deaktiviert')}</span>
        <Switch
          checked={host.enabled}
          disabled={busy}
          label={host.enabled ? `${host.domain} deaktivieren` : `${host.domain} aktivieren`}
          onChange={toggle}
        />
      </span>
    {/if}
  </div>
  {#if host}
    <span class="muted small">
      {t('{0} · Version {1}{2}', host.node.name, host.version, host.enabled || host.draft ? '' : t(' · deaktiviert, wird nicht an Caddy übertragen'))}
    </span>
  {/if}
  {#if host && maint}
    <div class="maint" role="status">
      <span>
        {#if host.maintenance_active}
          {maint.title}{host.maintenance?.reason ? ` · ${host.maintenance.reason}` : ''}
        {:else}
          {t('Wartung geplant: {0}{1}', formatWhen(host.maintenance?.start), host.maintenance?.end ? ` – ${formatWhen(host.maintenance.end)}` : '')}
        {/if}
      </span>
      {#if session.isAdmin}
        <span class="spacer"></span>
        <Button variant="secondary" size="sm" label={host.maintenance_active ? t('Wartung beenden') : t('Absagen')} disabled={busy} onClick={endMaintenance} />
      {/if}
    </div>
  {/if}
  <nav use:showCurrentTab class="tabs" aria-label={t('Bereiche des Hosts')}>
    {#each tabs as item (item.id)}
      <a
        href={`#/hosts/${hostId}${item.path}`}
        class:on={item.id === tab}
        aria-current={item.id === tab ? 'page' : undefined}
        onclick={item.id === tab ? undefined : leave}>{item.label}</a
      >
    {/each}
  </nav>
</header>

{#if maintenanceOpen && host}
  <MaintenanceDialog hosts={[host]} onDone={reload} onClose={() => (maintenanceOpen = false)} />
{/if}

<style>
  .maint {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    padding: 10px 14px;
    border-radius: var(--radius);
    border: 1px solid rgba(229, 164, 67, 0.45);
    background: rgba(229, 164, 67, 0.1);
    font-size: 13px;
  }
  .head {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .crumb {
    font-size: 13px;
    font-weight: 500;
    text-decoration: none;
  }
  .title-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px 14px;
  }
  h1 {
    margin: 0;
    font-size: 24px;
    letter-spacing: -0.02em;
    overflow-wrap: anywhere;
  }
  .spacer {
    flex: 1;
  }
  .enabled {
    display: inline-flex;
    align-items: center;
    gap: 10px;
  }
  .muted {
    color: var(--text-muted);
  }
  .small {
    font-size: 13px;
  }
  .tabs {
    display: flex;
    gap: 4px;
    margin-top: 10px;
    border-bottom: 1px solid var(--border);
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;
  }
  .tabs a {
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    padding: 0 14px;
    border-bottom: 2px solid transparent;
    color: var(--text-muted);
    font-size: 14px;
    font-weight: 500;
    text-decoration: none;
    white-space: nowrap;
  }
  .tabs a:hover {
    color: var(--text);
  }
  .tabs a.on {
    color: var(--text);
    border-bottom-color: var(--accent);
  }
</style>
