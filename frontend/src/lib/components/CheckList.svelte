<script lang="ts">
  import { t, tApi } from '../i18n';
  import Icon from './Icon.svelte';
  import type { Check } from '../api';

  interface Props {
    checks: Check[];
    busy?: boolean;
    /** nächsten freien Port übernehmen */
    onPort?: (port: number) => void;
  }

  let { checks, busy = false, onPort }: Props = $props();

  const icon = { ok: 'check', warn: 'warn', bad: 'close', info: 'info' } as const;
</script>

<ul class="checks" aria-busy={busy}>
  {#each checks as c (c.key)}
    <li>
      <span class="icon {c.status}"><Icon name={icon[c.status]} size={12} strokeWidth={3} /></span>
      <div class="body">
        <span class="title">{tApi(c.title)}</span>
        <span class="detail">{tApi(c.detail)}</span>
        {#if c.hosts?.length || (c.port && onPort)}
          <span class="more">
            {#each c.hosts ?? [] as h (h.id)}<a href={`#/hosts/${h.id}`} target="_blank">{h.domain}</a>{/each}
            {#if c.port && onPort}<button type="button" onclick={() => c.port && onPort(c.port)}>{t('Freien Port {0} nehmen', c.port)}</button>{/if}
          </span>
        {/if}
      </div>
    </li>
  {:else}
    <li class="empty">{busy ? t('Prüfe …') : t('Domain und Ziel eingeben – die Prüfungen laufen automatisch.')}</li>
  {/each}
</ul>

<style>
  .checks {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-direction: column;
  }
  li {
    display: flex;
    gap: 12px;
    padding: 10px 0;
    border-top: 1px solid var(--border);
  }
  .empty {
    color: var(--text-muted);
    font-size: 13px;
  }
  .icon {
    width: 22px;
    height: 22px;
    flex-shrink: 0;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
  .ok {
    background: rgba(76, 195, 138, 0.18);
    color: var(--ok-text);
  }
  .warn {
    background: var(--warn-soft);
    color: var(--warn-text);
  }
  .bad {
    background: var(--bad-soft);
    color: var(--bad-text);
  }
  .info {
    background: var(--surface-raised);
    color: var(--text-muted);
  }
  .body {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }
  .title {
    font-weight: 500;
  }
  .more {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 12px;
    font-size: 13px;
  }
  .more button {
    padding: 0;
    border: none;
    background: none;
    color: var(--accent-text);
    font: inherit;
    text-decoration: underline;
    cursor: pointer;
  }
  .detail {
    font-size: 13px;
    color: var(--text-muted);
    overflow-wrap: anywhere;
  }
</style>
