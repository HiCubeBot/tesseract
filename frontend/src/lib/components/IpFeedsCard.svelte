<script lang="ts">
  // Einstellungen › Integrationen: IP-Listen aus dem Netz für die Einordnung der Anfragen
  import { t } from '../i18n';
  import { api, formatAgo } from '../api';
  import { fmt } from '../stats';
  import { toasts } from '../toast.svelte';
  import Button from './Button.svelte';
  import StatusPill from './StatusPill.svelte';
  import Switch from './Switch.svelte';

  interface Feed {
    key: string;
    kind: string;
    label: string;
    source: string;
    enabled: boolean;
    count: number | null;
    updated_at: string | null;
    error: string | null;
  }

  let feeds = $state<Feed[]>([]);
  let busy = $state(false);
  const active = $derived(feeds.filter((f) => f.enabled).map((f) => f.key));
  const failed = $derived(feeds.filter((f) => f.enabled && f.error));
  const oldest = $derived(
    feeds
      .filter((f) => f.enabled && f.updated_at)
      .map((f) => f.updated_at as string)
      .sort()[0] ?? null
  );
  const KINDS = [
    ['bots', t('Echte Bots erkennen'), t('Veröffentlichte Adressen der Betreiber – entlarvt falsche Googlebots.')],
    ['flag', t('Auffällige Adressen kennzeichnen'), t('Durch Angriffe oder Missbrauch aufgefallen.')],
    ['datacenter', t('Rechenzentren'), t('Unterscheidet Heimanschlüsse von Servern und VPNs.')]
  ];

  api.get<Feed[]>('/ip-feeds').then((f) => (feeds = f), () => {});

  async function run(call: () => Promise<Feed[]>) {
    busy = true;
    try {
      feeds = await call();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      busy = false;
    }
  }
  const save = (enabled: string[]) => run(() => api.put<Feed[]>('/ip-feeds', { enabled }));
</script>

<section class="card" aria-labelledby="feeds-title">
  <div class="row">
    <h2 id="feeds-title">{t('IP-Listen für die Einordnung')}</h2>
    {#if !active.length}<StatusPill tone="neutral" label={t('ausgeschaltet')} />
    {:else if failed.length}<StatusPill tone="bad" label={t('{0} Listen mit Fehler', failed.length)} />
    {:else if oldest}<StatusPill tone="ok" label={t('aktuell')} />
    {:else}<StatusPill tone="neutral" label={t('noch nicht geladen')} />{/if}
    {#if active.length && oldest}<span class="muted small">{formatAgo(oldest)}</span>{/if}
  </div>
  <p class="muted small">
    {t('Helfen unter Statistik › Absender, Anfragen einzuordnen. Sie kennzeichnen nur und sperren nichts. Der Controller holt eingeschaltete Listen täglich; an die Anbieter gehen keine Besucherdaten.')}
  </p>
  {#each KINDS as [kind, title, text] (kind)}
    <div class="group">
      <span class="title">{title}</span>
      <span class="muted small">{text}</span>
      <ul>
        {#each feeds.filter((f) => f.kind === kind) as f (f.key)}
          <li>
            <Switch checked={f.enabled} disabled={busy} label={f.label} onChange={(on) => save(on ? [...active, f.key] : active.filter((k) => k !== f.key))} />
            <span class="name">{f.label}</span>
            <span class="muted small info" class:bad={!!f.error} title={f.source}>
              {f.error ?? (f.enabled && f.count !== null ? t('{0} Netze · {1}', fmt(f.count), formatAgo(f.updated_at)) : f.source)}
            </span>
          </li>
        {/each}
      </ul>
    </div>
  {/each}
  <div class="row">
    <Button label={busy ? t('Lädt …') : t('Alle einschalten')} disabled={busy || active.length === feeds.length} onClick={() => save(feeds.map((f) => f.key))} />
    <Button variant="secondary" label={t('Jetzt aktualisieren')} disabled={busy || !active.length} onClick={() => run(() => api.post<Feed[]>('/ip-feeds/refresh'))} />
  </div>
</section>

<style>
  h2 {
    margin: 0;
    font-size: 16px;
  }
  h2 {
    margin: 0;
  }
  .small {
    font-size: 13px;
    margin: 0;
  }
  .group {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .title {
    font-weight: 600;
    font-size: 14px;
  }
  ul {
    list-style: none;
    margin: 6px 0 0;
    padding: 0;
  }
  li {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 36px;
    font-size: 14px;
  }
  .name {
    flex-shrink: 0;
  }
  .info {
    flex: 1;
    min-width: 0;
    text-align: right;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .info.bad {
    color: var(--bad-text);
  }
</style>
