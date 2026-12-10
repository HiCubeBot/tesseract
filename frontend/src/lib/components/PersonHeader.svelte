<script lang="ts">
  import { showCurrentTab } from '../mobile';
  import { t } from '../i18n';
  // Kopf der Personen-Seiten: Name, Status und Tabs (Übersicht · Standorte · Statistik)
  import StatusPill from './StatusPill.svelte';
  import type { Person } from '../api';

  export type PersonTab = 'overview' | 'locations' | 'stats';

  interface Props {
    personId: number;
    person: Person | null;
    tab: PersonTab;
  }

  let { personId, person, tab }: Props = $props();

  const tabs: { id: PersonTab; label: string; path: string }[] = [
    { id: 'overview', label: t('Übersicht'), path: '' },
    { id: 'locations', label: t('Standorte'), path: '/locations' },
    { id: 'stats', label: t('Statistik'), path: '/stats' }
  ];
  const suspended = $derived(person?.devices.filter((d) => d.suspended_at).length ?? 0);
</script>

<header class="head">
  <a href="#/users" class="crumb">{t('← Nutzer')}</a>
  <div class="title-row">
    <h1>{person?.name ?? '…'}</h1>
    {#if person?.disabled}<StatusPill tone="bad" label={t('gesperrt')} />{/if}
    {#if suspended}<StatusPill tone="warn" label={t('{0} Gerät(e) vorläufig gesperrt', suspended)} />{/if}
  </div>
  {#if person}
    <span class="muted small">
      {t('{0} · {1} von {2} Geräten', person.groups.map((g) => g.name).join(', ') || t('keine Gruppe'), person.active_devices, person.max_devices)}
    </span>
  {/if}
  <nav use:showCurrentTab class="tabs" aria-label={t('Bereiche der Person')}>
    {#each tabs as item (item.id)}
      <a href={`#/users/${personId}${item.path}`} class:on={item.id === tab} aria-current={item.id === tab ? 'page' : undefined}>{item.label}</a>
    {/each}
  </nav>
</header>

<style>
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
