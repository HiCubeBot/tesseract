<script lang="ts">
  import { t } from '../i18n';
  // Nutzung nach Wochentag × Uhrzeit (Ortszeit) – stündliche Werte aus der API
  import { fmt, weekGrid, WEEKDAYS } from '../stats';

  interface Props {
    hourly: { t: string; n: number }[];
  }

  let { hourly }: Props = $props();
  let cell = $state<{ d: number; h: number } | null>(null);

  const grid = $derived(weekGrid(hourly));
  const max = $derived(Math.max(1, ...grid.flat()));
  /** Sequenziell, ein Farbton (Akzent-Violett), hell = wenig → kräftig = viel */
  const shade = (v: number) => `rgba(144, 133, 233, ${0.15 + 0.85 * (v / max)})`;
  const top = $derived.by(() => {
    let best = { d: 0, h: 0, v: 0 };
    grid.forEach((row, d) => row.forEach((v, h) => v > best.v && (best = { d, h, v })));
    return best.v ? t('{0} {1}–{2} Uhr', WEEKDAYS[best.d], best.h, best.h + 1) : null;
  });
</script>

<p class="muted small">{t('Wochentag × Uhrzeit (Ortszeit)')}{#if top} {t('· am meisten los: {0}', top)}{/if}</p>
<div class="heat" role="img" aria-label={t('Nutzung nach Wochentag und Uhrzeit{0}', top ? t(', am meisten ') + top : '')}>
  <div class="hours" aria-hidden="true">
    <span></span>
    {#each Array(24) as _, h (h)}<span>{h % 6 === 0 ? t('{0} Uhr', h) : ''}</span>{/each}
  </div>
  {#each grid as row, d (d)}
    <div class="heat-row">
      <span class="day">{WEEKDAYS[d]}</span>
      {#each row as v, h (h)}
        <span
          class="cell"
          role="presentation"
          title={t('{0} {1} Uhr: {2} Anfragen', WEEKDAYS[d], h, v)}
          style:background={v ? shade(v) : 'var(--surface-raised)'}
          onmouseenter={() => (cell = { d, h })}
          onmouseleave={() => (cell = null)}
        ></span>
      {/each}
    </div>
  {/each}
</div>
<p class="muted small hint">
  {#if cell}{t('{0} {1}–{2} Uhr: {3} Anfragen', WEEKDAYS[cell.d], cell.h, cell.h + 1, fmt(grid[cell.d][cell.h]))}{:else}{t('Feld berühren für Einzelwerte')}{/if}
</p>

<style>
  .small {
    font-size: 13px;
    margin: 0;
  }
  .muted {
    color: var(--text-muted);
  }
  .heat {
    display: flex;
    flex-direction: column;
    gap: 3px;
    overflow-x: auto;
  }
  .hours,
  .heat-row {
    display: grid;
    grid-template-columns: 32px repeat(24, minmax(14px, 1fr));
    gap: 3px;
    min-width: 420px;
  }
  .hours span {
    font-size: 11px;
    color: var(--text-muted);
    white-space: nowrap;
  }
  .day {
    font-size: 12px;
    color: var(--text-muted);
    align-self: center;
  }
  .cell {
    height: 20px;
    border-radius: 3px;
  }
  .hint {
    min-height: 1.5em;
  }
</style>
