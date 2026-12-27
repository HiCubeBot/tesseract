<script lang="ts">
  // Öffnet den Dienst hinter einem Host in einem neuen Tab
  import { t } from '../i18n';
  import { openUrl } from '../hosts';
  import type { Host } from '../api';
  import Icon from './Icon.svelte';

  let { host }: { host: Pick<Host, 'domain' | 'enabled' | 'draft'> } = $props();
  const url = $derived(openUrl(host));
</script>

{#if url}
  <a class="open" href={url} target="_blank" rel="noopener noreferrer" title={t('{0} öffnen', host.domain)} aria-label={t('{0} in neuem Tab öffnen', host.domain)}>
    <Icon name="external" size={15} strokeWidth={2} />
  </a>
{/if}

<style>
  .open {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    flex-shrink: 0;
    vertical-align: middle;
    border-radius: var(--radius);
    color: var(--text-muted);
  }
  .open:hover {
    color: var(--accent-text);
    background: var(--surface-hover);
  }
  @media (pointer: coarse) {
    .open {
      width: 44px;
      height: 44px;
    }
  }
</style>
