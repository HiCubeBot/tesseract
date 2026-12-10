<script lang="ts">
  import { locale, t } from '../i18n';
  // Statistik › Nutzung, Personen (#53): aktiv, neu, ungenutzt, Ablauf, Host-Anmeldungen, Ranking
  import KpiCard from './KpiCard.svelte';
  import Alert from './Alert.svelte';
  import { api, formatAgo, formatBytes, formatDay } from '../api';
  import { fmt } from '../stats';
  import { session } from '../session.svelte';

  interface Dev {
    id: number;
    name: string;
    person_id: number;
    person: string;
    platform: string;
    created_at: string;
    last_seen: string | null;
    not_after: string;
  }
  interface People {
    group: { id: number; name: string } | null;
    groups: { id: number; name: string }[];
    persons: number;
    active: number;
    days: { day: string; active: number }[];
    weeks: { week: string; active: number }[];
    new_persons: { id: number; person: string; at: string }[];
    new_devices: Dev[];
    inactive_days: number;
    idle_devices: Dev[];
    idle_persons: { id: number; person: string; last: string | null }[];
    expiring: Dev[];
    logins: {
      success: number;
      failed: number;
      methods: Record<string, number>;
      persons: { id: number | null; person: string; success: number; failed: number }[];
    };
    ranking: { id: number | null; person: string; requests: number; bytes: number }[];
  }

  interface Props {
    /** '7d' oder '30d' */
    range: string;
  }

  let { range }: Props = $props();
  let groupId = $state<number | ''>('');
  let idleDays = $state(30);
  let data = $state<People | null>(null);
  let error = $state('');
  let rankBy = $state<'requests' | 'bytes'>('requests');

  const METHODS: Record<string, string> = {
    password: t('Passwort'),
    totp: 'TOTP',
    passkey: t('Passkey'),
    recovery: t('Wiederherstellungscode')
  };

  $effect(() => {
    const q = new URLSearchParams({ range, inactive_days: String(idleDays) });
    if (groupId !== '') q.set('group_id', String(groupId));
    api.get<People>(`/stats/people?${q}`).then(
      (d) => {
        data = d;
        error = '';
      },
      (e) => (error = e instanceof Error ? e.message : String(e))
    );
  });

  const maxDay = $derived(Math.max(1, ...(data?.days.map((d) => d.active) ?? [1])));
  const ranking = $derived(data ? [...data.ranking].sort((a, b) => b[rankBy] - a[rankBy]).slice(0, 15) : []);
  const maxRank = $derived(Math.max(1, ...ranking.map((r) => r[rankBy])));
  const userHref = (id: number | null, tab = '') => (id && session.isAdmin ? `#/users/${id}${tab}` : '');
  const dayLabel = (d: string) => new Date(d + 'T12:00:00Z').toLocaleDateString(locale, { weekday: 'short', day: 'numeric', month: 'numeric' });
</script>

<section class="head">
  <h2 class="section-title">{t('Personen')}</h2>
  <span class="spacer"></span>
  <label class="inline">
    {t('Gruppe')}
    <select class="input" bind:value={groupId}>
      <option value="">{t('alle')}</option>
      {#each data?.groups ?? [] as g (g.id)}<option value={g.id}>{g.name}</option>{/each}
    </select>
  </label>
  <label class="inline">
    {t('ungenutzt seit')}
    <select class="input" bind:value={idleDays}>
      <option value={14}>{t('14 Tagen')}</option>
      <option value={30}>{t('30 Tagen')}</option>
      <option value={90}>{t('90 Tagen')}</option>
    </select>
  </label>
</section>

{#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}

{#if data}
  {@const d = data}
  <section class="kpis" aria-label={t('Kennzahlen Personen')}>
    <KpiCard label={t('Aktive Personen')} value={fmt(d.active)} sub={t('von {0} · Gerät oder Host-Anmeldung', fmt(d.persons))} spark={d.days.map((x) => x.active)} />
    <KpiCard label={t('Neue Personen')} value={fmt(d.new_persons.length)} sub={d.new_persons.map((p) => p.person).slice(0, 3).join(', ') || t('keine')} />
    <KpiCard label={t('Neue Geräte')} value={fmt(d.new_devices.length)} sub={d.new_devices.map((x) => x.name).slice(0, 3).join(', ') || t('keine')} />
    <KpiCard
      label={t('Host-Anmeldungen')}
      value={fmt(d.logins.success)}
      tone={d.logins.failed > d.logins.success ? 'warn' : 'neutral'}
      sub={t('{0} Fehlversuche', fmt(d.logins.failed))}
    />
  </section>

  <section class="grid2">
    <div class="card">
      <h3>{t('Aktive Personen pro Tag')}</h3>
      <div class="cols" role="img" aria-label={t('Aktive Personen pro Tag')}>
        {#each d.days as x (x.day)}
          <div class="col" title={t('{0}: {1} aktiv', dayLabel(x.day), x.active)}>
            <span class="bar" style:height="{(x.active / maxDay) * 100}%"></span>
          </div>
        {/each}
      </div>
      <p class="muted tiny">
        {t('Pro Woche:')}
        {d.weeks.map((w) => `${w.week.split('-')[1]} ${w.active}`).join(' · ') || '–'}
        · {t('Tage in UTC')}
      </p>
    </div>

    <div class="card">
      <div class="row">
        <h3>{t('Ranking')}</h3>
        <span class="spacer"></span>
        <div class="seg" role="group" aria-label={t('Ranking nach')}>
          <button type="button" class:on={rankBy === 'requests'} aria-pressed={rankBy === 'requests'} onclick={() => (rankBy = 'requests')}>{t('Anfragen')}</button>
          <button type="button" class:on={rankBy === 'bytes'} aria-pressed={rankBy === 'bytes'} onclick={() => (rankBy = 'bytes')}>{t('Daten')}</button>
        </div>
      </div>
      {#if ranking.length}
        <ul class="bars">
          {#each ranking as r (r.person)}
            <li>
              <div class="bar-top">
                {#if userHref(r.id)}<a class="plain" href={userHref(r.id, '/stats')}>{r.person}</a>{:else}<span>{r.person}</span>{/if}
                <span class="val">{rankBy === 'requests' ? fmt(r.requests) : formatBytes(r.bytes)}</span>
              </div>
              <div class="track"><div class="fill" style:width="{(r[rankBy] / maxRank) * 100}%"></div></div>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted small">{t('Keine Zugriffe mit Gerätezertifikat im Zeitraum.')}</p>
      {/if}
    </div>
  </section>

  <section class="card">
    <h3>{t('Host-Anmeldung')}</h3>
    <p class="muted small">
      {t('{0} erfolgreich, {1} Fehlversuche', fmt(d.logins.success), fmt(d.logins.failed))}
      {#if Object.keys(d.logins.methods).length}· {Object.entries(d.logins.methods).map(([m, n]) => `${METHODS[m] ?? m} ${fmt(n)}`).join(' · ')}{/if}
    </p>
    {#if d.logins.persons.length}
      <div class="scroll">
        <table class="table">
          <thead><tr><th>{t('Person')}</th><th class="num">{t('Erfolgreich')}</th><th class="num">{t('Fehlversuche')}</th></tr></thead>
          <tbody>
            {#each d.logins.persons as p (p.person)}
              <tr>
                <td>{#if userHref(p.id)}<a href={userHref(p.id, '/stats')}>{p.person}</a>{:else}{p.person}{/if}</td>
                <td class="num">{fmt(p.success)}</td>
                <td class="num" class:warn-text={p.failed > 0}>{fmt(p.failed)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  </section>

  <section class="grid2">
    <div class="card">
      <h3>{t('Ungenutzt seit {0} Tagen', d.inactive_days)}</h3>
      <p class="muted small">{t('Kandidaten zum Aufräumen: Gerät unter Nutzer sperren, Person sperren oder löschen.')}</p>
      {#if d.idle_devices.length || d.idle_persons.length}
        <div class="scroll">
          <table class="table">
            <thead><tr><th>{t('Gerät bzw. Person')}</th><th>{t('Zuletzt genutzt')}</th></tr></thead>
            <tbody>
              {#each d.idle_persons as p (p.id)}
                <tr>
                  <td>{#if userHref(p.id)}<a href={userHref(p.id)}>{p.person}</a>{:else}{p.person}{/if} <span class="muted small">· {t('Person')}</span></td>
                  <td>{p.last ? formatAgo(p.last) : t('nie')}</td>
                </tr>
              {/each}
              {#each d.idle_devices as x (x.id)}
                <tr>
                  <td>{x.name} <span class="muted small">· {#if userHref(x.person_id)}<a href={userHref(x.person_id)}>{x.person}</a>{:else}{x.person}{/if}</span></td>
                  <td>{x.last_seen ? formatAgo(x.last_seen) : t('nie')}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {:else}
        <p class="muted small">{t('Alles in Benutzung.')}</p>
      {/if}
    </div>

    <div class="card">
      <h3>{t('Zertifikate laufen bald ab')}</h3>
      <p class="muted small">{t('In den nächsten 30 Tagen – mit letzter Nutzung, damit du weißt, ob sich Verlängern lohnt.')}</p>
      {#if d.expiring.length}
        <div class="scroll">
          <table class="table">
            <thead><tr><th>{t('Gerät')}</th><th>{t('Läuft ab')}</th><th>{t('Zuletzt genutzt')}</th></tr></thead>
            <tbody>
              {#each d.expiring as x (x.id)}
                <tr>
                  <td>{x.name} <span class="muted small">· {#if userHref(x.person_id)}<a href={userHref(x.person_id)}>{x.person}</a>{:else}{x.person}{/if}</span></td>
                  <td>{formatDay(x.not_after)}</td>
                  <td>{x.last_seen ? formatAgo(x.last_seen) : t('nie')}</td>
                </tr>
              {/each}
            </tbody>
          </table>
        </div>
      {:else}
        <p class="muted small">{t('Keine.')}</p>
      {/if}
    </div>
  </section>
{/if}

<style>
  .head,
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 14px;
  }
  .section-title {
    margin: 8px 0 0;
    font-size: 18px;
  }
  .spacer {
    flex: 1;
  }
  .inline {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: var(--text-muted);
  }
  .inline .input {
    width: auto;
  }
  .kpis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
    gap: 12px;
  }
  .grid2 {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    align-items: start;
  }
  @media (max-width: 1000px) {
    .grid2 {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .card {
    display: flex;
    flex-direction: column;
    gap: 10px;
    min-width: 0;
  }
  h3 {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
  }
  .muted {
    color: var(--text-muted);
  }
  .small {
    font-size: 13px;
    margin: 0;
  }
  .tiny {
    font-size: 12px;
    margin: 0;
  }
  .warn-text {
    color: var(--warn-text);
  }
  .cols {
    display: flex;
    align-items: flex-end;
    gap: 3px;
    height: 120px;
  }
  .col {
    flex: 1;
    height: 100%;
    display: flex;
    align-items: flex-end;
    background: var(--surface-raised);
    border-radius: 3px;
  }
  .bar {
    width: 100%;
    background: #8b7cf6;
    border-radius: 3px;
  }
  .seg {
    display: inline-flex;
    border: 1px solid var(--border-input);
    border-radius: var(--radius);
    overflow: hidden;
  }
  .seg button {
    min-height: 32px;
    padding: 0 10px;
    border: 0;
    background: transparent;
    color: var(--text-muted);
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }
  .seg button.on {
    background: var(--surface-active);
    color: var(--text);
  }
  .bars {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .bar-top {
    display: flex;
    justify-content: space-between;
    gap: 10px;
    font-size: 13px;
  }
  .plain {
    color: var(--text);
    text-decoration: none;
  }
  .plain:hover {
    text-decoration: underline;
  }
  .val {
    font-variant-numeric: tabular-nums;
  }
  .track {
    margin-top: 4px;
    height: 4px;
    border-radius: 2px;
    background: var(--surface-raised);
  }
  .fill {
    height: 100%;
    border-radius: 2px;
    background: #8b7cf6;
  }
  .scroll {
    overflow-x: auto;
  }
  .num {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
</style>
