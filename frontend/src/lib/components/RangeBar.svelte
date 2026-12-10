<script lang="ts">
  // Zeitraum der Seite (#51): feste Bereiche, eigener Ausschnitt als Chip, zurück, herauszoomen
  import { t } from '../i18n';
  import { isSpan, spanLabel } from '../stats';
  import type { TimeView } from '../timeview.svelte';
  import SegmentedControl from './SegmentedControl.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    tv: TimeView;
    /** Beschriftungen der festen Bereiche (gleiche Reihenfolge wie tv.presets) */
    labels: string[];
  }

  let { tv, labels }: Props = $props();
  const value = $derived(tv.value);
</script>

<div class="rangebar">
  <SegmentedControl
    options={labels}
    selected={tv.presetIndex}
    groupLabel={t('Zeitraum')}
    onChange={(i) => tv.set(tv.presets[i])}
  />
  {#if isSpan(value)}
    <span class="chip" title={t('Eigener Zeitraum')}>
      {spanLabel(value)}
      <button type="button" class="x" aria-label={t('Eigenen Zeitraum aufheben')} onclick={() => tv.set(tv.fallback)}>
        <Icon name="close" size={13} />
      </button>
    </span>
  {/if}
  <span class="tools">
    <button type="button" class="tool" disabled={!tv.stack.length} onclick={() => tv.back()} title={t('Vorherige Auswahl')}>
      {t('Zurück')}
    </button>
    <button type="button" class="tool" disabled={!tv.canZoomOut} onclick={() => tv.zoomOut()} title={t('Zeitraum verdoppeln')}>
      <Icon name="search" size={13} />{t('Herauszoomen')}
    </button>
  </span>
</div>

<style>
  .rangebar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 3px 4px 3px 10px;
    border-radius: var(--radius-pill);
    background: var(--accent-soft);
    border: 1px solid var(--accent-border);
    color: var(--accent-text);
    font-size: 0.85rem;
    font-weight: 500;
    white-space: nowrap;
  }
  .x {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 22px;
    height: 22px;
    border: none;
    border-radius: 50%;
    background: transparent;
    color: inherit;
    cursor: pointer;
  }
  .x:hover {
    background: var(--surface-hover);
  }
  .tools {
    display: inline-flex;
    gap: 4px;
  }
  .tool {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    min-height: 30px;
    padding: 4px 10px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--text-soft);
    font: inherit;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .tool:hover:not(:disabled) {
    background: var(--surface-hover);
    color: var(--text);
  }
  .tool:disabled {
    opacity: 0.45;
    cursor: default;
  }
</style>
