<script lang="ts">
  import { locale, t } from '../i18n';
  // Statistik einer Person (#53): unter Nutzer › Person › Statistik und als eigene Statistik
  // unter „Mein Zugang“. Verlauf mit Vorzeitraum, Hosts, Geräte, Zeiten, Abgelehnte,
  // Host-Anmeldungen und Standorte.
  import Alert from './Alert.svelte';
  import RangeBar from './RangeBar.svelte';
  import KpiCard from './KpiCard.svelte';
  import LineChart from './LineChart.svelte';
  import StatusPill from './StatusPill.svelte';
  import WeekHeatmap from './WeekHeatmap.svelte';
  import { api, countryName, formatAgo, formatBytes, formatDate, LOG_REASONS, PLATFORMS, type LogReason } from '../api';
  import { bucketize, fmt, isSpan, logsHref, spanLabel, stepLabel, viewQuery, type Bucket, type Range, type View } from '../stats';
  import { TimeView } from '../timeview.svelte';

  interface PersonStats {
    person: { id: number; name: string };
    since: string;
    requests: { total: number; previous: number };
    bytes: { out: number; previous: number };
    denied: { total: number; reasons: Record<string, number> };
    hourly: { t: string; requests: number; previous: number; bytes: number; denied: number }[];
    heat: { t: string; n: number }[];
    hosts: { host: string; count: number; bytes: number; share: number; last: string | null }[];
    devices: {
      id: number | null;
      name: string;
      platform: string | null;
      status: string | null;
      suspended: boolean;
      requests: number;
      bytes: number;
      last_seen: string | null;
      os: string | null;
      client: string | null;
      client_kind: 'browser' | 'app' | 'bot' | null;
    }[];
    logins: {
      success: number;
      failed: number;
      methods: Record<string, number>;
      hosts: { host: string; count: number }[];
      last: string | null;
    };
    locations: { countries: { country: string; count: number }[]; open_alerts: number };
    source: string;
  }

  interface Props {
    /** API-Pfad ohne Zeitraum, z. B. „/stats/person?person_id=3“ bzw. „/stats/me“ */
    endpoint: string;
    /** Links zu Logs und Standorten (nur Admins bzw. Lesen) */
    links?: boolean;
    /** Link zum Tab Standorte dieser Person */
    locationsHref?: string;
  }

  let { endpoint, links = false, locationsHref = '' }: Props = $props();

  const RANGE_LABEL: Record<Range, string> = { '24h': t('Vortag'), '7d': t('Vorwoche'), '30d': t('Vormonat') };
  const METHODS: Record<string, string> = {
    password: t('Passwort'),
    totp: 'TOTP',
    passkey: t('Passkey'),
    recovery: t('Wiederherstellungscode')
  };
  const tv = new TimeView(['24h', '7d', '30d'], '7d');
  const view = $derived(tv.value as View);

  let data = $state<PersonStats | null>(null);
  let error = $state('');
  let loading = $state(false);
  let metric = $state<'requests' | 'bytes'>('requests');

  $effect(() => {
    const q = viewQuery(view);
    const url = endpoint + (endpoint.includes('?') ? '&' : '?') + q;
    loading = true;
    api
      .get<PersonStats>(url)
      .then((d) => {
        if (viewQuery(view) === q) {
          data = d;
          error = '';
        }
      })
      .catch((e) => (error = e instanceof Error ? e.message : String(e)))
      .finally(() => (loading = false));
  });

  const delta = (cur: number, prev: number) => (prev === 0 ? null : ((cur - prev) / prev) * 100);
  const buckets = $derived(data ? bucketize(data.hourly as never, view, ['requests', 'previous', 'bytes', 'denied']) : []);
  const spark = (key: string) => buckets.map((b) => b.values[key] ?? 0);
  const lineSeries = $derived(
    metric === 'requests'
      ? [
          { key: 'requests', label: t('Anfragen'), color: '#8B7CF6' },
          { key: 'previous', label: t('Vorzeitraum'), color: '#8A91A0', dashed: true }
        ]
      : [{ key: 'bytes', label: t('Daten'), color: '#8B7CF6' }]
  );
  const maxHost = $derived(Math.max(1, ...(data?.hosts.map((h) => h.count) ?? [1])));
  const reasonLabel = (r: string) => LOG_REASONS[r as LogReason]?.label ?? r;
  const personQ = $derived(data ? ['person:', '"', data.person.name, '"'].join('') : '');
  const logsLink = (q: string) => (isSpan(view) ? logsHref(view.from, view.to, q) : `#/logs?q=${encodeURIComponent(q)}`);
  const pick = (b: Bucket) => {
    if (links && data) location.hash = logsHref(b.start, b.end ?? b.start, personQ);
  };
</script>

<div class="toolbar">
  <span class="muted small">
    {#if data}
      {isSpan(view) ? spanLabel(view) : t('Seit {0}', new Date(data.since).toLocaleString(locale, { dateStyle: 'short', timeStyle: 'short' }))}
      {#if data.source !== 'sqlite'} {t('· aus {0}', data.source === 'loki' ? t('Loki') : t('VictoriaLogs'))}{/if}
    {/if}
    {#if loading} {t('· lädt …')}{/if}
  </span>
  <span class="spacer"></span>
  <RangeBar {tv} labels={[t('24 Stunden'), t('7 Tage'), t('30 Tage')]} />
</div>

{#if error}<Alert tone="bad" title={t('Statistik nicht verfügbar')} text={error} />{/if}

{#if data}
  {@const d = data}
  <section class="kpis" aria-label={t('Kennzahlen')}>
    <KpiCard
      label={t('Anfragen')}
      value={fmt(d.requests.total)}
      delta={delta(d.requests.total, d.requests.previous)}
      sub={t('zum {0}', isSpan(view) ? t('Vorzeitraum') : RANGE_LABEL[view as Range])}
      spark={spark('requests')}
      selected={metric === 'requests'}
      onclick={() => (metric = 'requests')}
    />
    <KpiCard
      label={t('Daten')}
      value={formatBytes(d.bytes.out)}
      delta={delta(d.bytes.out, d.bytes.previous)}
      sub={t('ausgeliefert')}
      spark={spark('bytes')}
      selected={metric === 'bytes'}
      onclick={() => (metric = 'bytes')}
    />
    <KpiCard
      label={t('Abgelehnt')}
      value={fmt(d.denied.total)}
      tone={d.denied.total ? 'warn' : 'neutral'}
      sub={d.denied.total ? Object.entries(d.denied.reasons).map(([r, n]) => `${reasonLabel(r)} ${fmt(n)}`).join(' · ') : t('nichts abgelehnt')}
      spark={spark('denied')}
    />
    <KpiCard
      label={t('Host-Anmeldungen')}
      value={fmt(d.logins.success)}
      tone={d.logins.failed > d.logins.success ? 'warn' : 'neutral'}
      sub={d.logins.failed ? t('{0} Fehlversuche', fmt(d.logins.failed)) : t('keine Fehlversuche')}
    />
  </section>

  <section class="card">
    <h2>{t('{0} pro {1}', metric === 'requests' ? t('Anfragen') : t('Daten'), stepLabel(view))}</h2>
    <LineChart
      {buckets}
      series={lineSeries}
      label={t('{0} im Zeitraum', metric === 'requests' ? t('Anfragen') : t('Daten'))}
      format={metric === 'bytes' ? formatBytes : fmt}
      onselect={(from, to) => tv.select(from, to)}
      onpick={links ? pick : undefined}
    />
    <p class="muted tiny">{t('Zeitraum mit gedrückter Maustaste aufziehen (Touch: lang drücken und ziehen).')}</p>
  </section>

  <section class="grid2">
    <div class="card">
      <h2>{t('Genutzte Dienste')}</h2>
      {#if d.hosts.length}
        <ul class="bars">
          {#each d.hosts as h (h.host)}
            <li>
              <div class="bar-top">
                {#if links}<a class="mono plain" href={logsLink(`${personQ} host:${h.host}`)}>{h.host}</a>{:else}<span class="mono">{h.host}</span>{/if}
                <span class="val">
                  <span class="muted">{h.last ? formatAgo(h.last) : ''}</span>
                  <span>{h.share.toLocaleString(locale)} %</span>
                  <span>{fmt(h.count)}</span>
                </span>
              </div>
              <div class="track"><div class="fill" style:width="{(h.count / maxHost) * 100}%"></div></div>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="muted small">{t('Keine Anfragen mit Gerätezertifikat im Zeitraum.')}</p>
      {/if}
    </div>

    <div class="card">
      <h2>{t('Wann wird genutzt?')}</h2>
      <WeekHeatmap hourly={d.heat} />
    </div>
  </section>

  <section class="card">
    <h2>{t('Geräte im Vergleich')}</h2>
    <div class="scroll">
      <table class="table">
        <thead>
          <tr>
            <th>{t('Gerät')}</th>
            <th>{t('System')}</th>
            <th>{t('Browser / App')}</th>
            <th class="num">{t('Anfragen')}</th>
            <th class="num">{t('Daten')}</th>
            <th>{t('Zuletzt gesehen')}</th>
          </tr>
        </thead>
        <tbody>
          {#each d.devices as dev (dev.name)}
            <tr>
              <td>
                <strong>{dev.name}</strong>
                {#if dev.suspended}<StatusPill tone="bad" label={t('vorläufig gesperrt')} />{:else if dev.status && dev.status !== 'active'}<StatusPill tone="neutral" label={dev.status === 'revoked' ? t('gesperrt') : t('abgelaufen')} dot={false} />{/if}
              </td>
              <td>{dev.os ?? (dev.platform ? (PLATFORMS[dev.platform] ?? dev.platform) : '–')}</td>
              <td>{dev.client ?? '–'}</td>
              <td class="num">{fmt(dev.requests)}</td>
              <td class="num">{formatBytes(dev.bytes)}</td>
              <td>{#if dev.last_seen}<time datetime={dev.last_seen} title={formatDate(dev.last_seen)}>{formatAgo(dev.last_seen)}</time>{:else}–{/if}</td>
            </tr>
          {:else}
            <tr><td colspan="6" class="muted">{t('Keine Geräte.')}</td></tr>
          {/each}
        </tbody>
      </table>
    </div>
  </section>

  <section class="grid2">
    <div class="card">
      <h2>{t('Host-Anmeldung')}</h2>
      {#if d.logins.success || d.logins.failed}
        <dl>
          <dt>{t('Erfolgreich')}</dt>
          <dd>{fmt(d.logins.success)}{#if d.logins.last} · {t('zuletzt {0}', formatAgo(d.logins.last))}{/if}</dd>
          <dt>{t('Fehlversuche')}</dt>
          <dd class:warn-text={d.logins.failed > 0}>{fmt(d.logins.failed)} <span class="muted small">{t('(falsches Passwort, TOTP oder Passkey)')}</span></dd>
          <dt>{t('Faktoren')}</dt>
          <dd>{Object.entries(d.logins.methods).map(([m, n]) => `${METHODS[m] ?? m} ${fmt(n)}`).join(' · ') || '–'}</dd>
          <dt>{t('Dienste')}</dt>
          <dd class="mono small">{d.logins.hosts.map((h) => `${h.host} (${fmt(h.count)})`).join(', ') || '–'}</dd>
        </dl>
      {:else}
        <p class="muted small">{t('Keine Host-Anmeldungen im Zeitraum.')}</p>
      {/if}
    </div>

    <div class="card">
      <div class="row">
        <h2>{t('Standorte')}</h2>
        <span class="spacer"></span>
        {#if locationsHref}<a class="small" href={locationsHref}>{t('Alle Standorte')}</a>{/if}
      </div>
      {#if d.locations.open_alerts}
        <p class="small warn-text">{t('{0} offene Warnung(en) zu auffälligen Orten', d.locations.open_alerts)}</p>
      {/if}
      {#if d.locations.countries.length}
        <p class="small">{d.locations.countries.map((c) => `${countryName(c.country)} (${fmt(c.count)})`).join(', ')}</p>
      {:else}
        <p class="muted small">{t('Keine Standorte im Zeitraum.')}</p>
      {/if}
    </div>
  </section>
{/if}

<style>
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 14px;
  }
  .spacer {
    flex: 1;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 10px;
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
  h2 {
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
  .mono {
    font-family: var(--font-mono);
  }
  .warn-text {
    color: var(--warn-text);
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
  .bar-top > :first-child {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .plain {
    color: var(--text);
    text-decoration: none;
  }
  .plain:hover {
    text-decoration: underline;
  }
  .val {
    display: inline-flex;
    gap: 10px;
    flex-shrink: 0;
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
  dl {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 6px 14px;
    margin: 0;
    font-size: 13px;
  }
  dt {
    color: var(--text-muted);
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
</style>
