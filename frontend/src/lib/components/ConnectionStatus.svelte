<script lang="ts">
  // Stand eines eingebundenen Dienstes: je Node verbunden / nicht erreichbar / nicht geprüft
  import { t, tApi } from '../i18n';
  import { formatAgo } from '../api';
  import { integrations, type Draft, type Kind } from '../integrations.svelte';
  import Button from './Button.svelte';
  import StatusPill from './StatusPill.svelte';

  interface Props {
    kind: Kind;
    /** Eingaben im Formular – so lässt sich auch vor dem Speichern testen */
    draft?: Draft;
    canTest?: boolean;
  }

  let { kind, draft = {}, canTest = true }: Props = $props();

  const TONES = { ok: 'ok', bad: 'bad', unknown: 'neutral' } as const;
  const state = $derived(integrations.states[kind]);
  const busy = $derived(!!integrations.busy[kind]);
  const unsaved = $derived.by(() => {
    const d = integrations.drafts[kind];
    return d && d.key === JSON.stringify(draft) ? d : null;
  });
  const results = $derived(unsaved?.results ?? state?.results ?? []);
</script>

<div class="connection" aria-live="polite">
  <div class="lines">
    {#each results as r (r.node)}
      <div class="line">
        <StatusPill tone={TONES[r.status]} label={tApi(r.text)} />
        <span class="mono small">{r.node}</span>
        <span class="muted small">
          {#if r.version}{t('Version {0}', r.version)} ·{/if}
          {unsaved ? t('geprüft, noch nicht gespeichert') : t('geprüft {0}', formatAgo(r.at))}
        </span>
        {#if r.hint}<span class="hint small">{tApi(r.hint)}</span>{/if}
      </div>
    {:else}
      <div class="line">
        <StatusPill tone="neutral" label={busy ? t('Prüft …') : state?.configured ? t('noch nicht geprüft') : t('nicht eingerichtet')} />
      </div>
    {/each}
    {#if integrations.errors[kind]}<p class="hint small bad">{tApi(integrations.errors[kind])}</p>{/if}
  </div>
  <Button
    variant="secondary"
    size="sm"
    icon="refresh"
    label={busy ? t('Prüft …') : t('Verbindung testen')}
    disabled={busy || !canTest}
    onClick={() => integrations.test(kind, draft)}
  />
</div>

<style>
  .connection {
    display: flex;
    flex-wrap: wrap;
    gap: 10px 16px;
    align-items: flex-start;
    justify-content: space-between;
    padding: 12px;
    border-radius: var(--radius);
    background: var(--bg-sunken);
  }
  .lines {
    display: flex;
    flex: 1 1 260px;
    flex-direction: column;
    gap: 10px;
    min-width: 0;
  }
  .line {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 10px;
    align-items: center;
  }
  .small {
    font-size: 12px;
    line-height: 1.5;
  }
  .hint {
    flex-basis: 100%;
    margin: 0;
    color: var(--text-soft);
  }
  .bad {
    color: var(--bad-text);
  }
</style>
