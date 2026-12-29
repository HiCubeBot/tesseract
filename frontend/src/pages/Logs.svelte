<script lang="ts">
  import { locale, t } from '../lib/i18n';
  import { onDestroy } from 'svelte';
  import { session } from '../lib/session.svelte';
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import StatsTabs from '../lib/components/StatsTabs.svelte';
  import SegmentedControl from '../lib/components/SegmentedControl.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import Button from '../lib/components/Button.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import {
    api,
    countryName,
    formatAgo,
    formatBytes,
    LOG_REASONS,
    type LogDetail,
    type LogEntry,
    type LogPage,
    type LogSource,
    wafRuleHref
  } from '../lib/api';
  import { toasts } from '../lib/toast.svelte';
  import { spanLabel, type Span } from '../lib/stats';

  const FILTERS = ['all', 'denied', 'mtls', 'waf', 'ip'] as const;
  // Links aus der Statistik: #/logs?q=…&filter=…
  const hashParams = new URLSearchParams(location.hash.split('?')[1] ?? '');

  let entries = $state<LogEntry[]>([]);
  let sources = $state<LogSource[]>([]);
  let geoip = $state(false);
  let store = $state<'local' | 'loki' | 'victorialogs'>('local');
  let filter = $state(Math.max(0, FILTERS.indexOf((hashParams.get('filter') ?? 'all') as (typeof FILTERS)[number])));
  const initialQuery = hashParams.get('q') ?? '';
  // Zeitfenster aus einem Diagramm (#51): ?from=…&to=… (ISO)
  function spanFromHash(): Span | null {
    const f = hashParams.get('from');
    const to = hashParams.get('to');
    if (!f || !to) return null;
    const s = { from: new Date(f), to: new Date(to) };
    return Number.isNaN(s.from.getTime()) || Number.isNaN(s.to.getTime()) ? null : s;
  }
  const initialSpan = spanFromHash();
  let span = $state<Span | null>(initialSpan);
  let query = $state(initialQuery);
  let applied = $state(initialQuery);
  let node = $state('');
  // Live nur, wenn das Fenster bis jetzt reicht
  let live = $state(!initialSpan || initialSpan.to.getTime() > Date.now() - 60e3);
  let error = $state('');
  let loading = $state(false);
  let more = $state(true);
  let selected = $state<LogDetail | null>(null);
  let busy = $state(false);

  const PAGE = 100;

  function fullQuery(): string {
    return [applied.trim(), node ? `node:${node}` : ''].filter(Boolean).join(' ');
  }

  function params(extra: Record<string, string | number> = {}): string {
    const p = new URLSearchParams({ q: fullQuery(), filter: FILTERS[filter], limit: String(PAGE) });
    if (span) {
      p.set('from', span.from.toISOString());
      p.set('to', span.to.toISOString());
    }
    for (const [k, v] of Object.entries(extra)) p.set(k, String(v));
    return p.toString();
  }

  async function load() {
    loading = true;
    try {
      const r = await api.get<LogPage>(`/logs?${params()}`);
      entries = r.entries;
      sources = r.sources;
      geoip = r.geoip;
      store = r.store;
      more = r.entries.length === PAGE;
      error = '';
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loading = false;
    }
  }

  async function older() {
    const last = entries.at(-1);
    if (!last) return;
    const r = await api.get<LogPage>(`/logs?${params({ before_id: last.id })}`);
    entries = [...entries, ...r.entries];
    more = r.entries.length === PAGE;
  }

  async function poll() {
    if (!live || loading || error) return;
    const first = entries[0];
    try {
      const r = await api.get<LogPage>(`/logs?${params(first ? { after_id: first.id } : {})}`);
      sources = r.sources;
      if (r.entries.length) entries = [...r.entries, ...entries].slice(0, 1000);
    } catch {
      /* nächster Versuch */
    }
  }

  load();
  const timer = setInterval(poll, 3000);
  onDestroy(() => clearInterval(timer));

  function clearSpan() {
    span = null;
    const [path, query = ''] = location.hash.split('?');
    const p = new URLSearchParams(query);
    p.delete('from');
    p.delete('to');
    const qs = p.toString();
    history.replaceState(history.state, '', `${location.pathname}${location.search}${path}${qs ? `?${qs}` : ''}`);
    live = true;
    load();
  }

  function search(e: Event) {
    e.preventDefault();
    applied = query;
    load();
  }

  function showIp(ip: string) {
    query = applied = `ip:${ip}`;
    filter = 0;
    selected = null;
    load();
  }

  async function open(e: LogEntry) {
    if (selected?.id === e.id) {
      selected = null;
      return;
    }
    try {
      selected = await api.get<LogDetail>(`/logs/${e.id}`);
    } catch (err) {
      toasts.show('bad', err instanceof Error ? err.message : String(err));
    }
  }

  async function ban(d: LogDetail) {
    busy = true;
    try {
      await api.post('/bans', { ip: d.ip, hours: 24, reason: t('aus den Logs: {0} {1}{2}', d.method, d.host, d.uri).slice(0, 250) });
      toasts.show('ok', t('{0} ist für 24 Stunden auf allen Nodes gesperrt.', d.ip));
      selected = await api.get<LogDetail>(`/logs/${d.id}`);
    } catch (err) {
      toasts.show('bad', err instanceof Error ? err.message : String(err), 10000);
    } finally {
      busy = false;
    }
  }

  async function exclude(d: LogDetail) {
    busy = true;
    try {
      const r = await api.post<{ ok: boolean; added: number[]; host: string; error: string | null }>(`/logs/${d.id}/exclude`);
      if (!r.added.length) toasts.show('info', t('Die Regeln sind für {0} schon ausgenommen.', r.host));
      else if (r.ok) toasts.show('ok', t('Ausnahme {0} für {1} angelegt und übertragen.', r.added.join(', '), r.host));
      else toasts.show('warn', t('Ausnahme gespeichert, aber nicht übertragen: {0}', r.error), 10000);
      selected = await api.get<LogDetail>(`/logs/${d.id}`);
    } catch (err) {
      toasts.show('bad', err instanceof Error ? err.message : String(err), 10000);
    } finally {
      busy = false;
    }
  }

  const time = (iso: string) =>
    new Date(iso).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  const day = (iso: string) => new Date(iso).toLocaleDateString(locale, { day: '2-digit', month: '2-digit' });
  const today = new Date().toDateString();
  const short = (host: string) => host.split('.')[0];

  function statusTone(e: LogEntry): string {
    if (e.status === 0) return 'bad';
    if (e.status >= 400 || e.reason !== 'ok') return 'bad';
    if (e.status >= 300) return 'muted';
    return 'ok';
  }

  function reasonText(e: LogEntry): string {
    if (e.reason === 'waf') return `WAF ${e.waf_rules[0] ?? ''}`.trim();
    if (e.reason !== 'ok') return LOG_REASONS[e.reason].label;
    if (e.waf_rules.length) return t('ok · WAF meldet {0}', e.waf_rules[0]);
    if (e.device) return t('ok · Gerät erkannt');
    return 'ok';
  }

  const delivering = $derived(sources.filter((s) => s.state !== 'offline' && s.state !== 'pending'));
  const offline = $derived(sources.filter((s) => s.state === 'offline'));
  const scoreRules = new Set([949110, 949111, 959100, 980130, 980140, 980170]);
</script>

<AppShell active="stats">
  <PageHeader
    title={t('Logs')}
    subtitle={t('{0} von {1} Node{2} liefern{3}', delivering.length, sources.length, sources.length === 1 ? '' : 's', offline.length ? t(' · {0} puffert lokal und liefert nach', offline.map((s) => s.node).join(', ')) : '')}
  />
  <StatsTabs current="#/logs" />

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}
  {#if !loading && !error && entries.length === 0 && !applied && filter === 0}
    <Alert
      tone="info"
      title={t('Noch keine Einträge')}
      text={t('Caddy schreibt das Zugriffs-Log, sobald TESSERACT_CADDY_ACCESS_LOG (Controller) bzw. TESSERACT_AGENT_ACCESS_LOG (Nodes) gesetzt ist – im Compose-Stack schon so. Neue Anfragen erscheinen hier nach wenigen Sekunden.')}
    />
  {/if}

  <form class="row toolbar" onsubmit={search}>
    <SegmentedControl
      groupLabel={t('Filter')}
      options={[t('Alle'), t('Abgelehnt'), t('Ohne Zertifikat'), 'WAF', t('IP-Filter')]}
      bind:selected={filter}
      onChange={() => load()}
    />
    <label class="search">
      <Icon name="search" size={16} strokeWidth={2} />
      <span class="visually-hidden">{t('Logs durchsuchen')}</span>
      <input type="search" placeholder={t('host:git status:403 ip:… rule:942100 oder Text')} bind:value={query} />
    </label>
    <label class="node-select">
      <span>{t('Node')}</span>
      <select class="input" bind:value={node} onchange={() => load()}>
        <option value="">{t('Alle Nodes')}</option>
        {#each sources as s (s.node)}<option value={s.node}>{s.node}</option>{/each}
      </select>
    </label>
    <button type="button" class="live" aria-pressed={live} onclick={() => (live = !live)}>
      <span class="dot"></span>{t('Live')}
    </button>
    {#if span}
      <span class="span-chip" title={t('Nur Einträge aus diesem Zeitfenster')}>
        {spanLabel(span)}
        <button type="button" aria-label={t('Zeitfenster aufheben')} onclick={clearSpan}><Icon name="close" size={13} /></button>
      </span>
    {/if}
  </form>

  <div class="layout" class:with-detail={selected !== null}>
    <div class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th scope="col">{t('Zeit')}</th>
            <th scope="col">{t('Host · Node')}</th>
            <th scope="col">{t('Anfrage')}</th>
            <th scope="col">{t('Status')}</th>
            <th scope="col">{t('Wer')}</th>
            <th scope="col">{t('Grund')}</th>
          </tr>
        </thead>
        <tbody>
          {#each entries as e (e.id)}
            <tr class:sel={selected?.id === e.id} onclick={() => open(e)}>
              <td class="mono small nowrap">
                {#if new Date(e.ts).toDateString() !== today}<span class="muted">{day(e.ts)} </span>{/if}{time(e.ts)}
              </td>
              <td class="nowrap"><span class="strong">{short(e.host)}</span> <span class="muted small">· {e.node}</span></td>
              <td class="mono small req">
                <button type="button" class="link" aria-expanded={selected?.id === e.id}>{e.method} {e.uri}</button>
              </td>
              <td class="mono small strong {statusTone(e)}">{e.status === 0 ? 'abgebrochen' : e.status}</td>
              <td class="small nowrap">
                {#if e.device}<span class="device">{e.device} · {e.person}</span>
                {:else}<span class="mono">{e.ip}</span>{#if e.country} <span class="muted">{e.country}</span>{/if}{/if}
              </td>
              <td class="small nowrap"><span class="key {LOG_REASONS[e.reason].tone}"></span>{reasonText(e)}</td>
            </tr>
          {:else}
            {#if !loading}<tr><td colspan="6" class="muted">{t('Keine Treffer.')}</td></tr>{/if}
          {/each}
        </tbody>
      </table>
      {#if more && entries.length}
        <div class="more"><Button variant="ghost" size="sm" label={t('Ältere laden')} onClick={older} /></div>
      {/if}
    </div>

    {#if selected}
      {@const d = selected}
      {@const rules = d.waf_rules.filter((r) => !scoreRules.has(r))}
      <aside class="card detail" aria-label={t('Details')}>
        <div class="row">
          <span class="muted small">{new Date(d.ts).toLocaleString(locale)} · {d.node}</span>
          <span class="spacer"></span>
          <Button variant="ghost" size="sm" icon="close" label={t('Schließen')} onClick={() => (selected = null)} />
        </div>
        <h2>
          {#if d.reason === 'waf'}{t('Von Coraza blockiert')}
          {:else if d.reason !== 'ok'}{t('Abgelehnt: {0}', LOG_REASONS[d.reason].label)}
          {:else if d.status >= 500}{t('Fehler beim Dienst')}
          {:else}{t('Anfrage')}{/if}
        </h2>
        <p class="mono req-full">{d.method} {d.host}{d.uri}</p>
        <dl>
          {#if d.waf_rules.length}
            <dt>{t('Regel')}</dt>
            <dd>
              {#each rules.length ? rules : d.waf_rules as r, i (r)}{i ? ', ' : ''}<a class="mono strong" href={wafRuleHref(r)}>{r}</a>{#if d.waf_targets?.[String(r)]}<span class="muted small"> ({d.waf_targets[String(r)]})</span>{/if}{/each}
              {#if d.waf_msg} · {d.waf_msg}{/if}
            </dd>
          {/if}
          {#if d.waf_score !== null}<dt>{t('Anomalie-Score')}</dt><dd>{d.waf_score}</dd>{/if}
          <dt>{t('Antwort')}</dt>
          <dd>
            {d.status === 0 ? t('Verbindung abgebrochen') : d.status}
            {#if d.reason !== 'ok'}{t(', nie beim Dienst angekommen')}{:else} {t('· {0} ms · {1}', d.duration_ms.toLocaleString(locale), formatBytes(d.size))}{/if}
          </dd>
          <dt>{t('Client')}</dt>
          <dd><span class="mono">{d.ip}</span>{#if d.country} · {countryName(d.country)}{/if}</dd>
          {#if d.device}<dt>{t('Gerät')}</dt><dd>{d.device} · {d.person}</dd>{/if}
          {#if d.net}<dt>{t('Netz-Regel')}</dt><dd>{d.net === '*' ? t('Alle anderen') : d.net}</dd>{/if}
          {#if d.user_agent}<dt>{t('Browser')}</dt><dd class="small">{d.user_agent}</dd>{/if}
          {#if d.proto}<dt>{t('Protokoll')}</dt><dd>{`HTTP/${d.proto}`}</dd>{/if}
          <dt>{t('Diese IP (24 h)')}</dt>
          <dd>{t('{0} Anfragen, {1} abgelehnt', d.ip_requests, d.ip_denied)}{#if d.ip_banned} · <strong>{t('gesperrt')}</strong>{/if}</dd>
        </dl>
        <div class="actions">
          {#if !d.ip_banned && !d.device && session.isAdmin}
            <Button variant="danger" size="sm" label={t('IP 24 h sperren')} disabled={busy} onClick={() => ban(d)} />
          {/if}
          {#if rules.length && d.host_id && session.isAdmin}
            {#if rules.every((r) => d.waf_exclusions.includes(r))}
              <span class="muted small">{t('Regel {0} ist für diesen Host bereits ausgenommen.', rules.join(', '))}</span>
            {:else}
              <Button
                variant="secondary"
                size="sm"
                label={t('Fehlalarm: gezielte Ausnahme …')}
                href={`#/waf?tab=exceptions&new=1&host_id=${d.host_id}&rule_id=${rules[0]}&target=${encodeURIComponent(d.waf_targets?.[String(rules[0])] ?? '')}&path=${encodeURIComponent(d.uri.split('?')[0])}`}
              />
              <Button variant="ghost" size="sm" label={t('Regel für {0} ganz ausnehmen', short(d.host))} disabled={busy} onClick={() => exclude(d)} />
            {/if}
          {/if}
          <Button variant="ghost" size="sm" label={t('Alle Einträge dieser IP')} onClick={() => showIp(d.ip)} />
          {#if d.host_id}<Button variant="ghost" size="sm" label={t('Host-Sicherheit')} href={`#/hosts/${d.host_id}/security`} />{/if}
        </div>
      </aside>
    {/if}
  </div>

  <p class="muted small">
    {t('Suche:')} <span class="mono">{t('host:git status:403 status:5xx ip:198.51.100.7 ip:198.51.100.0/24 reason:waf rule:942100 node:pi method:POST device:iphone person:anna country:DE net:Heimnetz city:Karlsruhe asn:AS3320')}</span>
    {t('und freier Text (Teil der Adresse).')} {#if !geoip}{t('Länder: TESSERACT_GEOIP_AUTO=dbip (automatisch) oder TESSERACT_GEOIP_DB setzen.')}{/if}
    {#if store !== 'local'}{t('Quelle: {0} (Einstellungen › Metriken).', store === 'loki' ? t('Loki') : t('VictoriaLogs'))}{/if}
    {#if sources.length}{t('Letzter Eintrag: {0}', sources.map((s) => `${s.node} ${formatAgo(s.last_entry_at)}`).join(' · '))}{/if}
  </p>
</AppShell>

<style>
  .span-chip {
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
  .span-chip button {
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
  .toolbar {
    gap: 12px;
  }
  .search {
    flex: 1 1 260px;
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 44px;
    padding: 0 12px;
    border-radius: var(--radius);
    background: var(--surface);
    border: 1px solid var(--border-input);
    color: var(--text-muted);
  }
  .search input {
    flex: 1;
    min-width: 0;
    border: none;
    outline: none;
    background: transparent;
    color: var(--text);
    font: inherit;
  }
  .node-select {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--text-muted);
    font-size: 13px;
  }
  .live {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    min-height: 44px;
    padding: 0 14px;
    border-radius: var(--radius);
    border: 1px solid var(--border-input);
    background: transparent;
    color: var(--text-muted);
    font: inherit;
    font-weight: 500;
    cursor: pointer;
  }
  .live .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--text-faint);
  }
  .live[aria-pressed='true'] {
    color: var(--text);
  }
  .live[aria-pressed='true'] .dot {
    background: var(--ok);
    box-shadow: 0 0 0 3px rgba(76, 195, 138, 0.2);
  }
  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
    align-items: start;
  }
  .layout.with-detail {
    grid-template-columns: minmax(0, 1fr) minmax(300px, 380px);
  }
  @media (max-width: 1100px) {
    .layout.with-detail {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  tbody tr {
    cursor: pointer;
  }
  tbody tr:hover {
    background: var(--overlay);
  }
  tr.sel {
    background: rgba(139, 124, 246, 0.1);
    box-shadow: inset 3px 0 0 var(--accent);
  }
  .req {
    max-width: 420px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .link {
    padding: 0;
    border: none;
    background: none;
    color: inherit;
    font: inherit;
    cursor: pointer;
    text-align: left;
  }
  .nowrap {
    white-space: nowrap;
  }
  .small {
    font-size: 12px;
  }
  .strong {
    font-weight: 600;
  }
  .ok {
    color: var(--ok-text);
  }
  .bad {
    color: var(--bad-text);
  }
  .device {
    color: var(--accent-text);
  }
  .key {
    display: inline-block;
    width: 9px;
    height: 9px;
    border-radius: 3px;
    margin-right: 6px;
    background: var(--text-faint);
  }
  .key.waf {
    background: #14a399;
  }
  .key.mtls {
    background: #8b7cf6;
  }
  .key.ip {
    background: #cf7d45;
  }
  .key.bad {
    background: #f07167;
  }
  .more {
    display: flex;
    justify-content: center;
    padding: 8px;
    border-top: 1px solid var(--border);
  }
  .detail h2 {
    margin: 0;
    font-size: 17px;
  }
  .req-full {
    margin: 0;
    padding: 10px 12px;
    border-radius: var(--radius);
    background: var(--bg-sunken);
    font-size: 12px;
    overflow-wrap: anywhere;
  }
  dl {
    margin: 0;
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 8px 14px;
    font-size: 13px;
  }
  dt {
    color: var(--text-muted);
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .actions {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
  }
  p.small {
    margin: 0;
    line-height: 1.6;
  }
</style>
