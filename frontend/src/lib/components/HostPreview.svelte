<script lang="ts">
  // Vorschaubild eines Hosts – nur sichtbar, wenn der Vorschau-Dienst eingerichtet ist
  import { t } from '../i18n';
  import { api, formatAgo, type Host } from '../api';
  import { openUrl } from '../hosts';
  import Icon from './Icon.svelte';

  interface Meta {
    enabled: boolean;
    image: boolean;
    taken_at: string | null;
    error: string | null;
  }

  let { host }: { host: Host } = $props();
  let meta = $state<Meta | null>(null);
  let busy = $state(false);
  let error = $state('');
  const id = $derived(host.id);
  const url = $derived(openUrl(host));
  const src = $derived(`/api/hosts/${id}/preview/image?v=${encodeURIComponent(meta?.taken_at ?? '')}`);

  $effect(() => {
    api.get<Meta>(`/hosts/${id}/preview`).then((m) => (meta = m), () => (meta = null));
  });

  async function reload() {
    busy = true;
    error = '';
    try {
      meta = await api.post<Meta>(`/hosts/${id}/preview`);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }
</script>

{#snippet picture()}
  {#if meta?.image}
    <img {src} alt={t('Vorschau von {0}', host.domain)} width="1280" height="800" />
  {:else}
    <span class="empty">{busy ? t('Bild wird aufgenommen …') : t('Noch kein Bild')}</span>
  {/if}
{/snippet}

{#if meta?.enabled}
  <section class="preview" aria-label={t('Vorschau')}>
    <div class="bar">
      <span class="mono">{host.domain}</span>
      <button type="button" class:busy disabled={busy} onclick={reload} title={t('Bild neu aufnehmen')} aria-label={t('Bild neu aufnehmen')}>
        <Icon name="refresh" size={14} strokeWidth={2} />
      </button>
    </div>
    {#if url}
      <a class="shot" href={url} target="_blank" rel="noopener noreferrer" title={t('{0} öffnen', host.domain)}>{@render picture()}</a>
    {:else}
      <div class="shot">{@render picture()}</div>
    {/if}
    {#if meta.taken_at || meta.error || error}
      <div class="foot">
        {#if meta.taken_at}<span class="muted">{t('Aufgenommen {0}', formatAgo(meta.taken_at))}</span>{/if}
        {#if error || meta.error}<span class="warn">{error || meta.error}</span>{/if}
      </div>
    {/if}
  </section>
{/if}

<style>
  .preview {
    border: 1px solid var(--border);
    border-radius: var(--radius-lg, 12px);
    overflow: hidden;
    background: var(--surface);
  }
  .bar {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 4px 6px 4px 14px;
    border-bottom: 1px solid var(--border);
    font-size: 12px;
    color: var(--text-muted);
  }
  .bar span {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .bar button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 30px;
    height: 30px;
    border: none;
    border-radius: var(--radius);
    background: transparent;
    color: inherit;
    cursor: pointer;
  }
  .bar button:hover {
    background: var(--surface-hover);
  }
  @media (pointer: coarse) {
    .bar button {
      width: 44px;
      height: 44px;
    }
  }
  .busy :global(svg) {
    animation: spin 1s linear infinite;
  }
  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .busy :global(svg) {
      animation: none;
      opacity: 0.4;
    }
  }
  .shot {
    display: flex;
    align-items: center;
    justify-content: center;
    aspect-ratio: 16 / 10;
    background: var(--surface-hover);
    text-decoration: none;
  }
  img {
    display: block;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: top;
  }
  .empty {
    font-size: 13px;
    color: var(--text-muted);
  }
  .foot {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 8px 14px;
    font-size: 12px;
    overflow-wrap: anywhere;
  }
  .warn {
    color: var(--warn-text);
  }
</style>
