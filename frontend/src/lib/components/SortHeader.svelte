<script lang="ts">
  // Spaltenkopf, der per Klick oder Tastatur sortiert
  import type { SortDir } from '../hostSort';

  interface Props {
    label: string;
    /** Richtung, wenn nach dieser Spalte sortiert ist, sonst null */
    dir: SortDir | null;
    onSort: () => void;
    end?: boolean;
  }

  let { label, dir, onSort, end = false }: Props = $props();
</script>

<th scope="col" class:end aria-sort={dir === 'asc' ? 'ascending' : dir === 'desc' ? 'descending' : 'none'}>
  <button type="button" class:on={dir !== null} onclick={onSort}>
    {label}<svg class:desc={dir === 'desc'} width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M5 1.5v7M2 4.5l3-3 3 3" /></svg>
  </button>
</th>

<style>
  .end {
    text-align: right;
  }
  button {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    margin: -6px;
    padding: 6px;
    border: none;
    border-radius: var(--radius);
    background: none;
    color: inherit;
    font: inherit;
    letter-spacing: inherit;
    text-transform: inherit;
    white-space: nowrap;
    cursor: pointer;
  }
  button:hover,
  .on {
    color: var(--text);
  }
  svg {
    flex-shrink: 0;
    fill: none;
    stroke: currentColor;
    stroke-width: 1.6;
    stroke-linecap: round;
    stroke-linejoin: round;
    opacity: 0;
  }
  button:hover svg,
  button:focus-visible svg {
    opacity: 0.5;
  }
  .on svg,
  button.on:hover svg {
    opacity: 1;
  }
  .desc {
    transform: rotate(180deg);
  }
</style>
