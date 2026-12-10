<script lang="ts">
  // Wartungsfenster des Uptime-Monitors (#54): wiederkehrend oder einmalig, mit Notiz
  import { t } from '../i18n';
  import type { MonitorWindow, MonitorSpan } from '../api';
  import { formatWhen } from '../maintenance';
  import Icon from './Icon.svelte';

  interface Props {
    windows: MonitorWindow[];
    grace: number;
    /** Zeitzone des Controllers */
    tz?: string;
    /** laufendes Fenster und die nächsten (vom Server, nur beim Bearbeiten) */
    current?: MonitorSpan | null;
    next?: MonitorSpan[];
  }

  let { windows = $bindable(), grace = $bindable(), tz = '', current = null, next = [] }: Props = $props();
  const id = $props.id();

  const DAYS = [t('Mo'), t('Di'), t('Mi'), t('Do'), t('Fr'), t('Sa'), t('So')];

  function today(h: number): string {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    d.setHours(h, 0, 0, 0);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  }

  function add(kind: 'weekly' | 'once') {
    windows = [
      ...windows,
      kind === 'weekly'
        ? { kind, days: [], start: '00:00', end: '00:45', note: '' }
        : { kind, days: [], start: today(8), end: today(12), note: '' }
    ];
  }

  function remove(i: number) {
    windows = windows.filter((_, j) => j !== i);
  }

  function toggleDay(w: MonitorWindow, d: number) {
    w.days = w.days.includes(d) ? w.days.filter((x) => x !== d) : [...w.days, d].sort();
  }

  function overnight(w: MonitorWindow): boolean {
    return w.kind === 'weekly' && !!w.start && !!w.end && w.end <= w.start;
  }
</script>

<div class="windows">
  <div class="head">
    <span class="title">{t('Wartungsfenster')}</span>
    <span class="muted small">
      {t('In diesen Zeiten prüft der Monitor weiter, meldet aber nichts; ein Ausfall zählt als Wartung. Ist der Dienst danach noch nicht erreichbar, kommt die Meldung wie sonst.')}
      {#if tz}{t('Zeiten in der Zeitzone des Controllers ({0}).', tz)}{/if}
    </span>
  </div>

  {#if current}
    <p class="now small">
      <Icon name="info" size={14} />
      {t('Jetzt im Wartungsfenster bis {0}', formatWhen(current.until))}{current.note ? ` · ${current.note}` : ''}
    </p>
  {/if}

  {#each windows as w, i (i)}
    <div class="row">
      <div class="line">
        <span class="kind">{w.kind === 'weekly' ? t('Wiederkehrend') : t('Einmalig')}</span>
        {#if w.kind === 'weekly'}
          <span class="days" role="group" aria-label={t('Wochentage (keiner gewählt = täglich)')}>
            {#each DAYS as label, d (d)}
              <button
                type="button"
                class="day"
                class:on={w.days.includes(d)}
                aria-pressed={w.days.includes(d)}
                onclick={() => toggleDay(w, d)}>{label}</button
              >
            {/each}
          </span>
          <span class="muted small">{w.days.length ? '' : t('täglich')}</span>
        {/if}
        <button type="button" class="icon-btn" aria-label={t('Fenster entfernen')} title={t('Fenster entfernen')} onclick={() => remove(i)}>
          <Icon name="trash" size={15} />
        </button>
      </div>
      <div class="line">
        {#if w.kind === 'weekly'}
          <label class="inline">
            {t('von')}
            <input class="input time" type="time" bind:value={w.start} required />
          </label>
          <label class="inline">
            {t('bis')}
            <input class="input time" type="time" bind:value={w.end} required />
          </label>
          {#if overnight(w)}<span class="muted small">{t('endet am Folgetag')}</span>{/if}
        {:else}
          <label class="inline">
            {t('von')}
            <input class="input" type="datetime-local" bind:value={w.start} required />
          </label>
          <label class="inline">
            {t('bis')}
            <input class="input" type="datetime-local" bind:value={w.end} required />
          </label>
        {/if}
        <input class="input note" bind:value={w.note} maxlength="100" placeholder={t('Notiz, z. B. Nextcloud-Backup')} aria-label={t('Notiz')} />
      </div>
    </div>
  {/each}

  <div class="actions">
    <button type="button" class="link-btn" onclick={() => add('weekly')}><Icon name="plus" size={14} />{t('Wiederkehrendes Fenster')}</button>
    <button type="button" class="link-btn" onclick={() => add('once')}><Icon name="plus" size={14} />{t('Einmaliges Fenster')}</button>
  </div>

  {#if windows.length}
    <label class="inline grace" for="{id}-grace">
      {t('Nachfrist')}
      <input id="{id}-grace" class="input num" type="number" min="0" max="120" bind:value={grace} />
      <span class="muted small">{t('Minuten nach dem Ende noch ohne Meldung')}</span>
    </label>
  {/if}

  {#if next.length}
    <div class="next small">
      <span class="muted">{t('Nächste Fenster:')}</span>
      <ul>
        {#each next as s (s.start)}
          <li>{formatWhen(s.start)} – {formatWhen(s.end)}{s.note ? ` · ${s.note}` : ''}</li>
        {/each}
      </ul>
    </div>
  {/if}
</div>

<style>
  .windows {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-top: 6px;
  }
  .head {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .title {
    font-weight: 600;
  }
  .row {
    display: flex;
    flex-direction: column;
    gap: 6px;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
  }
  .line {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .kind {
    font-weight: 500;
    min-width: 7em;
  }
  .days {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 3px;
  }
  .day {
    min-width: 2.4em;
    min-height: 28px;
    padding: 2px 6px;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: transparent;
    color: inherit;
    font: inherit;
    font-size: 0.85em;
    cursor: pointer;
  }
  .day.on {
    background: var(--accent);
    border-color: var(--accent);
    color: #fff;
  }
  .inline {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .time {
    width: 7.5em;
  }
  .num {
    width: 5em;
  }
  .note {
    flex: 1 1 12em;
    min-width: 10em;
  }
  .icon-btn {
    margin-left: auto;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 32px;
    min-height: 32px;
    border: none;
    background: transparent;
    color: var(--text-muted);
    cursor: pointer;
    border-radius: 6px;
  }
  .icon-btn:hover {
    color: var(--bad);
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 14px;
  }
  .link-btn {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    border: none;
    background: none;
    padding: 4px 0;
    color: var(--accent-text);
    font: inherit;
    cursor: pointer;
  }
  .now {
    display: flex;
    align-items: center;
    gap: 6px;
    margin: 0;
    color: var(--warn-text);
  }
  .next ul {
    margin: 4px 0 0;
    padding-left: 1.2em;
  }
</style>
