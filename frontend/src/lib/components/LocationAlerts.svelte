<script lang="ts">
  import { t } from '../i18n';
  // Warnungen bei auffälligem Standortwechsel (#52): Liste mit „Bekannt“, „Erledigt“ und
  // „Freigeben“ (vorläufig gesperrtes Gerät). Für die Nutzerliste (alle offenen) und je Person.
  import Button from './Button.svelte';
  import StatusPill from './StatusPill.svelte';
  import { api, formatAgo, formatDate, LOCATION_ACTIONS, LOCATION_RULES, placeLabel, type LocationAlert } from '../api';
  import { toasts } from '../toast.svelte';

  interface Props {
    alerts: LocationAlert[];
    /** Name der Person je Eintrag zeigen (Liste über alle Personen) */
    showPerson?: boolean;
    knownDays?: number;
    onChange?: () => void;
  }

  let { alerts, showPerson = false, knownDays = 14, onChange }: Props = $props();
  let busy = $state<number | null>(null);

  async function act(a: LocationAlert, what: 'known' | 'close' | 'release') {
    busy = a.id;
    try {
      if (what === 'known') {
        await api.post(`/locations/alerts/${a.id}/known`, { days: knownDays });
        toasts.show('ok', t('Für {0} Tage als bekannt markiert.', knownDays));
      } else if (what === 'close') {
        await api.post(`/locations/alerts/${a.id}/close`);
      } else if (a.device_id) {
        await api.post(`/devices/${a.device_id}/unsuspend`);
        toasts.show('ok', t('{0} ist wieder freigegeben.', a.device ?? ''));
      }
      onChange?.();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      busy = null;
    }
  }

  function detail(a: LocationAlert): string {
    const d = a.details;
    const to = d.to ? placeLabel(d.to) : a.ip;
    if ((a.kind === 'travel' || a.kind === 'concurrent') && d.from) {
      const when = d.minutes !== undefined ? t('{0} Min. später', d.minutes) : '';
      const speed = d.kmh ? ` · ${d.kmh} km/h` : '';
      return t('{0} → {1} · {2} km{3} · {4}', placeLabel(d.from, false), to, d.km ?? '?', speed, when);
    }
    return to;
  }
</script>

<ul class="alerts">
  {#each alerts as a (a.id)}
    <li class:open={a.status === 'open'}>
      <div class="main">
        <div class="title">
          <strong>{LOCATION_RULES[a.kind]?.label ?? a.kind}</strong>
          {#if showPerson}<a href={`#/users/${a.person_id}/locations`}>{a.person}</a>{/if}
          {#if a.device}<span class="muted">· {a.device}</span>{:else if a.details.source === 'login'}<span class="muted">· {t('Host-Anmeldung')}</span>{/if}
          {#if a.device_suspended}<StatusPill tone="bad" label={t('vorläufig gesperrt')} />{/if}
          {#if a.status === 'known'}<StatusPill tone="neutral" label={t('bekannt')} dot={false} />{/if}
          {#if a.status === 'closed'}<StatusPill tone="neutral" label={t('erledigt')} dot={false} />{/if}
        </div>
        <span class="small">{detail(a)}</span>
        <span class="muted small">
          <span class="mono">{a.ip}</span>
          {#if a.details.host}· {a.details.host}{/if}
          · <time datetime={a.created_at} title={formatDate(a.created_at)}>{formatAgo(a.created_at)}</time>
          · {LOCATION_ACTIONS[a.action]}
          {#if a.resolved_by}· {t('von {0}', a.resolved_by)}{/if}
        </span>
      </div>
      {#if a.status === 'open'}
        <div class="actions">
          {#if a.device_suspended}
            <Button size="sm" label={t('Freigeben')} disabled={busy === a.id} onClick={() => act(a, 'release')} />
          {/if}
          {#if a.kind !== 'concurrent'}
            <Button variant="secondary" size="sm" label={t('Bekannt')} disabled={busy === a.id} onClick={() => act(a, 'known')} />
          {/if}
          <Button variant="ghost" size="sm" label={t('Erledigt')} disabled={busy === a.id} onClick={() => act(a, 'close')} />
        </div>
      {/if}
    </li>
  {:else}
    <li class="muted small empty">{t('Keine Warnungen.')}</li>
  {/each}
</ul>

<style>
  .alerts {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-direction: column;
  }
  li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 14px;
    padding: 10px 0;
    border-top: 1px solid var(--border);
  }
  li:first-child {
    border-top: 0;
  }
  li.open .title strong {
    color: var(--warn-text);
  }
  .main {
    flex: 1 1 260px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .title {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 8px;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .muted {
    color: var(--text-muted);
  }
  .small {
    font-size: 13px;
    overflow-wrap: anywhere;
  }
  .mono {
    font-family: var(--font-mono);
  }
  .empty {
    padding: 6px 0;
  }
</style>
