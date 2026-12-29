<script lang="ts">
  import { t } from '../lib/i18n';
  // Statistik › Karte: zoombare Herkunftskarte mit Ländern, Städten und Netzbetreibern.
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import StatsTabs from '../lib/components/StatsTabs.svelte';
  import SegmentedControl from '../lib/components/SegmentedControl.svelte';
  import ZoomMap from '../lib/components/ZoomMap.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import { api, countryName, type Host, type NodeInfo } from '../lib/api';
  import { fmt } from '../lib/stats';
  import { toasts } from '../lib/toast.svelte';

  interface Summary {
    requests: number;
    denied: number;
    hosts: { host: string; count: number }[];
  }
  interface Focus extends Summary {
    asn: number | null;
    city: string | null;
    country: string | null;
    ips: { ip: string; count: number; denied: number }[];
  }
  interface Geo {
    countries: { country: string; count: number; denied: number }[];
    cities: { country: string; city: string; lat: number; lon: number; count: number; denied: number }[];
    asns: { asn: number; org: string; count: number }[];
    unknown: number;
    geoip: boolean;
    cities_db: boolean;
    asn_db: boolean;
    geoip_attribution: string | null;
    selected: (Summary & { country: string }) | null;
    focus: Focus | null;
  }
  /** Stadt oder Netzbetreiber, für die die häufigsten Adressen gezeigt werden */
  type Pick = { kind: 'city'; country: string; city: string } | { kind: 'asn'; asn: number; org: string };

  const RANGES = ['24h', '7d', '30d'] as const;
  const WHICH = ['all', 'denied', 'allowed'] as const;
  const WHICH_LABELS = [t('Alle'), t('Abgelehnt'), t('Angenommen')];
  const WHICH_COLORS = ['#3987E5', '#D95926', '#199E70'];
  let range = $state(0);
  let which = $state(0);
  let tab = $state(0);
  let node = $state('');
  let nodes = $state<NodeInfo[]>([]);
  // Vorauswahl per Link, z. B. #/stats-map?country=DE oder ?host=git.example.org
  const hashParams = () => new URLSearchParams(location.hash.split('?')[1] ?? '');
  let host = $state(hashParams().get('host')?.toLowerCase() ?? '');
  let hosts = $state<string[]>([]);
  // Darstellung: Punkte, eingefärbte Länder oder beides
  const VIEWS = [t('Punkte'), t('Länder'), t('Beides')];
  let view = $state(2);
  let data = $state<Geo | null>(null);
  // Ausgewähltes Land: Städte, Netzbetreiber und Zusammenfassung nur dieses Landes.
  let country = $state<string | null>(hashParams().get('country')?.toUpperCase().slice(0, 2) || null);
  let pick = $state<Pick | null>(null);
  let focus = $state<Focus | null>(null);
  let confirmBan = $state<string | null>(null);
  let detail = $state<Geo | null>(null);
  let error = $state('');
  let loading = $state(false);

  const query = () =>
    `range=${RANGES[range]}&which=${WHICH[which]}&node=${encodeURIComponent(node)}&host=${encodeURIComponent(host)}`;

  async function loadFocus() {
    const p = pick;
    if (!p) {
      focus = null;
      return;
    }
    const extra = p.kind === 'asn' ? `&asn=${p.asn}` : `&country=${p.country}&city=${encodeURIComponent(p.city)}`;
    try {
      const d = await api.get<Geo>(`/stats/geo?${query()}${extra}`);
      if (pick === p) focus = d.focus;
    } catch {
      focus = null;
    }
  }

  function choose(p: Pick | null) {
    pick = p;
    focus = null;
    confirmBan = null;
    loadFocus();
  }

  /** Suche für die Log-Ansicht zur Auswahl */
  function logsQuery(p: Pick, ip?: string): string {
    const term = (key: string, value: string) => key + ':' + value;
    const parts = ip
      ? [term('ip', ip)]
      : p.kind === 'asn'
        ? [term('asn', 'AS' + p.asn)]
        : [term('country', p.country), term('city', JSON.stringify(p.city))];
    if (host) parts.push(term('host', host));
    return `#/logs?q=${encodeURIComponent(parts.join(' '))}${which === 1 ? '&filter=denied' : ''}`;
  }

  async function ban(target: string) {
    if (confirmBan !== target) {
      confirmBan = target;
      return;
    }
    confirmBan = null;
    const where = pick?.kind === 'asn' ? `AS${pick.asn} ${pick.org}` : pick ? `${pick.city} (${pick.country})` : '';
    try {
      await api.post('/bans', { ip: target, hours: 24, reason: t('aus der Karte: {0}', where).slice(0, 250) });
      toasts.show('ok', t('{0} ist für 24 Stunden auf allen Nodes gesperrt.', target));
    } catch (err) {
      toasts.show('bad', err instanceof Error ? err.message : String(err), 10000);
    }
  }

  /** /24 bzw. /64 einer Adresse */
  function netOf(ip: string): string {
    if (ip.includes(':')) {
      const parts = ip.split(':').filter(Boolean);
      return `${parts.slice(0, 4).join(':')}::/64`;
    }
    const p = ip.split('.');
    return `${p[0]}.${p[1]}.${p[2]}.0/24`;
  }

  async function loadDetail() {
    const c = country;
    if (!c) {
      detail = null;
      return;
    }
    try {
      const d = await api.get<Geo>(`/stats/geo?${query()}&country=${c}`);
      if (country === c) detail = d;
    } catch {
      detail = null;
    }
  }

  function select(code: string | null) {
    country = code;
    detail = null;
    if (pick?.kind === 'city' && pick.country !== code) choose(null);
    if (code && tab === 0) tab = 1;
    if (!code) tab = 0;
    loadDetail();
  }

  // Link auf ein Land, während die Seite schon offen ist (gleiche Route, andere Abfrage)
  function onHash() {
    if (!location.hash.startsWith('#/stats-map')) return;
    const h = hashParams().get('host')?.toLowerCase() ?? '';
    if (h !== host) {
      host = h;
      load();
    }
    const c = hashParams().get('country')?.toUpperCase().slice(0, 2) || null;
    if (c !== country) select(c);
  }

  async function load() {
    loading = true;
    loadDetail();
    loadFocus();
    try {
      data = await api.get<Geo>(`/stats/geo?${query()}`);
      error = '';
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loading = false;
    }
  }
  load();
  api.get<NodeInfo[]>('/nodes').then((n) => (nodes = n.filter((x) => x.state !== 'pending')));
  api
    .get<Host[]>('/hosts')
    .then((h) => (hosts = h.map((x) => x.domain).sort()))
    .catch(() => (hosts = []));

  // Städte, wenn vorhanden – sonst Länder als Punkte
  const points = $derived.by(() => {
    if (!data) return [];
    if (data.cities.length) {
      const pts = data.cities.map((c) => ({
        key: `${c.country}|${c.city}|${c.lat}|${c.lon}`,
        label: c.city,
        country: c.country,
        count: c.count,
        denied: c.denied,
        lat: c.lat,
        lon: c.lon
      }));
      // Länder-Anteil ohne Stadt (z. B. nur Land bekannt) als Länderpunkt dazu
      const inCities = new Map<string, number>();
      for (const c of data.cities) inCities.set(c.country, (inCities.get(c.country) ?? 0) + c.count);
      for (const c of data.countries) {
        const rest = c.count - (inCities.get(c.country) ?? 0);
        if (rest > 0 && !inCities.has(c.country))
          pts.push({ key: c.country, label: countryName(c.country), country: c.country, count: rest, denied: c.denied } as never);
      }
      return pts;
    }
    return data.countries.map((c) => ({ key: c.country, label: countryName(c.country), country: c.country, count: c.count, denied: c.denied }));
  });
  const shade = $derived(view > 0 && data ? new Map(data.countries.map((c) => [c.country, c.count])) : null);

  /** Klick auf einen Punkt: Stadt → Adressen der Stadt, sonst das Land */
  function onPoint(p: { key: string; label: string; country: string }) {
    const parts = p.key.split('|');
    if (parts.length >= 2) {
      if (country !== p.country) select(p.country);
      tab = 1;
      choose({ kind: 'city', country: p.country, city: parts[1] });
    } else select(country === p.country ? null : p.country);
  }

  const TABS = [t('Länder'), t('Städte'), t('Netzbetreiber')];
  const list = $derived.by((): { key: string; label: string; note?: string; count: number; code?: string; pick?: Pick }[] => {
    if (!data) return [];
    if (tab === 0)
      return data.countries.slice(0, 40).map((c) => ({ key: c.country, label: countryName(c.country), count: c.count, code: c.country }));
    // Städte und Netzbetreiber: beim ausgewählten Land nur dessen
    const src = country ? detail : data;
    if (!src) return [];
    if (tab === 1)
      return src.cities
        .slice(0, 40)
        .map((c) => ({
          key: `${c.country}|${c.city}|${c.lat}`,
          label: c.city,
          note: country ? undefined : countryName(c.country),
          count: c.count,
          pick: { kind: 'city', country: c.country, city: c.city } as Pick
        }));
    return src.asns.slice(0, 40).map((a) => ({
      key: String(a.asn),
      label: a.org || `AS${a.asn}`,
      note: `AS${a.asn}`,
      count: a.count,
      pick: { kind: 'asn', asn: a.asn, org: a.org } as Pick
    }));
  });
  const sel = $derived(detail?.selected ?? null);
  const listMax = $derived(Math.max(1, ...list.map((i) => i.count)));
  const total = $derived((data?.countries ?? []).reduce((s, c) => s + c.count, 0));
  const unit = $derived([t('Anfragen'), t('abgelehnt'), t('angenommen')][which]);
  const samePick = (a: Pick | null, b: Pick | undefined) =>
    !!a && !!b && (a.kind === 'asn' ? b.kind === 'asn' && a.asn === b.asn : b.kind === 'city' && a.city === b.city && a.country === b.country);
</script>

<svelte:window onhashchange={onHash} />

<AppShell active="stats">
  <PageHeader title={t('Statistik')} subtitle={t('Woher die Anfragen kommen – nach Land, Stadt und Netzbetreiber.')} />
  <StatsTabs current="#/stats-map" />

  <div class="row">
    <SegmentedControl groupLabel={t('Zeitraum')} options={[t('Letzte 24 Stunden'), t('7 Tage'), t('30 Tage')]} bind:selected={range} onChange={load} />
    <SegmentedControl groupLabel={t('Welche Anfragen')} options={WHICH_LABELS} bind:selected={which} onChange={load} />
    <label class="node-select">
      <span>{t('Node')}</span>
      <select class="input" bind:value={node} onchange={load}>
        <option value="">{t('Alle Nodes')}</option>
        {#each nodes as n (n.id)}<option value={n.name}>{n.name}</option>{/each}
      </select>
    </label>
    <label class="node-select">
      <span>{t('Host')}</span>
      <select class="input" bind:value={host} onchange={load}>
        <option value="">{t('Alle Hosts')}</option>
        {#if host && !hosts.includes(host)}<option value={host}>{host}</option>{/if}
        {#each hosts as h (h)}<option value={h}>{h}</option>{/each}
      </select>
    </label>
    <SegmentedControl groupLabel={t('Darstellung')} options={VIEWS} bind:selected={view} />
    {#if loading}<span class="muted small">{t('lädt …')}</span>{/if}
  </div>

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}

  {#if data && !data.geoip}
    <Alert
      tone="info"
      title={t('Keine GeoIP-Datenbank')}
      text={t('Für die Karte eine Datenbank hinterlegen: TESSERACT_GEOIP_AUTO=dbip (Länder), dbip-city (mit Städten), jeweils wahlweise +asn (Netzbetreiber) – oder eine Datei mit TESSERACT_GEOIP_DB.')}
    />
  {/if}

  {#if data}
    <div class="layout">
      <section class="card map-card" aria-label={t('Karte')}>
        <ZoomMap
          {points}
          color={WHICH_COLORS[which]}
          {unit}
          selected={country}
          onSelect={select}
          {onPoint}
          bubbles={view !== 1}
          {shade}
          ring={which === 0}
          label={t('Weltkarte: {0} Anfragen nach Herkunft', WHICH_LABELS[which].toLowerCase())}
        />
        <p class="muted tiny">
          {t('{0} {1} mit bekannter Herkunft', fmt(total), unit)}{#if data.unknown} {t('· {0} ohne (private oder lokale Adressen)', fmt(data.unknown))}{/if}
          {#if data.geoip && !data.cities_db} {t('· Städte mit')} <span class="mono">TESSERACT_GEOIP_AUTO=dbip-city</span>{/if}
          {#if data.geoip_attribution} · <a href="https://db-ip.com" rel="noopener noreferrer" target="_blank">{data.geoip_attribution}</a>{/if}
        </p>
        {#if data.countries.length}
          <details class="as-table">
            <summary>{t('Als Tabelle')}</summary>
            <table>
              <caption class="sr-only">{t('Anfragen nach Land')}</caption>
              <thead>
                <tr><th scope="col">{t('Land')}</th><th scope="col" class="num">{t('Anfragen')}</th><th scope="col" class="num">{t('Abgelehnt')}</th><th scope="col" class="num">{t('Anteil')}</th></tr>
              </thead>
              <tbody>
                {#each data.countries as c (c.country)}
                  <tr>
                    <th scope="row"><button type="button" class="plain" onclick={() => select(c.country)}>{countryName(c.country)}</button></th>
                    <td class="num">{fmt(c.count)}</td>
                    <td class="num">{fmt(c.denied)}</td>
                    <td class="num">{c.count ? Math.round((100 * c.denied) / c.count) : 0} %</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </details>
        {/if}
      </section>

      <section class="card side" aria-label={t('Rangliste')}>
        {#if country}
          <div class="detail">
            <div class="detail-head">
              <h2>{countryName(country)}</h2>
              <button type="button" class="clear" onclick={() => select(null)} aria-label={t('Auswahl aufheben')} title={t('Alle Länder')}>×</button>
            </div>
            {#if sel}
              <dl>
                <div><dt>{t('Anfragen')}</dt><dd>{fmt(sel.requests)}</dd></div>
                <div>
                  <dt>{t('Abgelehnt')}</dt>
                  <dd class:warn={sel.denied > 0}>{fmt(sel.denied)}{sel.requests ? ` (${Math.round((100 * sel.denied) / sel.requests)} %)` : ''}</dd>
                </div>
              </dl>
              {#if sel.hosts.length}
                <span class="eyebrow">{t('Häufigste Ziele')}</span>
                <ul class="hosts">
                  {#each sel.hosts as h (h.host)}
                    <li><span class="mono ellipsis">{h.host === '-' ? t('ohne Host') : h.host}</span><span class="val">{fmt(h.count)}</span></li>
                  {/each}
                </ul>
              {/if}
              <a class="small" href={`#/logs?q=${encodeURIComponent(`country:${country}`)}${which === 1 ? '&filter=denied' : ''}`}>{t('Einträge in den Logs')}</a>
            {:else}
              <p class="muted small">{t('Lädt …')}</p>
            {/if}
          </div>
        {/if}
        {#if pick}
          <div class="detail">
            <div class="detail-head">
              <h2>{pick.kind === 'asn' ? pick.org || `AS${pick.asn}` : pick.city}</h2>
              <button type="button" class="clear" onclick={() => choose(null)} aria-label={t('Auswahl aufheben')}>×</button>
            </div>
            <span class="muted small">{pick.kind === 'asn' ? `AS${pick.asn}` : countryName(pick.country)}</span>
            {#if focus}
              <dl>
                <div><dt>{t('Anfragen')}</dt><dd>{fmt(focus.requests)}</dd></div>
                <div>
                  <dt>{t('Abgelehnt')}</dt>
                  <dd class:warn={focus.denied > 0}>{fmt(focus.denied)}{focus.requests ? ` (${Math.round((100 * focus.denied) / focus.requests)} %)` : ''}</dd>
                </div>
              </dl>
              {#if focus.ips.length}
                <span class="eyebrow">{t('Häufigste Adressen')}</span>
                <ul class="ips">
                  {#each focus.ips as ip (ip.ip)}
                    <li>
                      <a class="mono ellipsis" href={logsQuery(pick, ip.ip)} title={t('Einträge in den Logs')}>{ip.ip}</a>
                      <span class="val">{fmt(ip.count)}{#if ip.denied}<span class="warn-text"> · {fmt(ip.denied)}</span>{/if}</span>
                      <span class="ban-btns">
                        <button type="button" class="ban" class:armed={confirmBan === ip.ip} onclick={() => ban(ip.ip)}
                          >{confirmBan === ip.ip ? t('Wirklich sperren?') : t('Sperren')}</button
                        >
                        <button
                          type="button"
                          class="ban"
                          class:armed={confirmBan === netOf(ip.ip)}
                          title={t('Ganzes Netz {0} sperren', netOf(ip.ip))}
                          onclick={() => ban(netOf(ip.ip))}>{confirmBan === netOf(ip.ip) ? t('Wirklich?') : ip.ip.includes(':') ? '/64' : '/24'}</button
                        >
                      </span>
                    </li>
                  {/each}
                </ul>
                <p class="muted tiny">{t('Sperren gilt 24 Stunden auf allen Nodes, aufheben unter Sicherheit › Gesperrte IPs.')}</p>
              {/if}
              <a class="small" href={logsQuery(pick)}>{t('Alle Einträge in den Logs')}</a>
            {:else}
              <p class="muted small">{t('Lädt …')}</p>
            {/if}
          </div>
        {/if}
        <SegmentedControl groupLabel={t('Liste')} options={TABS} bind:selected={tab} />
        {#if list.length}
          <ul class="bars">
            {#each list as i (i.key)}
              <li>
                {#if i.code}
                  {@const code = i.code}
                  <button type="button" class="pick" class:on={country === code} onclick={() => select(country === code ? null : code)}>
                    <span class="bar-top">
                      <span class="ellipsis">{i.label}</span>
                      <span class="val">{fmt(i.count)}</span>
                    </span>
                    <span class="track"><span class="fill" style:width="{(i.count / listMax) * 100}%" style:background={WHICH_COLORS[which]}></span></span>
                  </button>
                {:else if i.pick}
                  {@const p = i.pick}
                  <button type="button" class="pick" class:on={samePick(pick, p)} onclick={() => choose(samePick(pick, p) ? null : p)}>
                    <span class="bar-top">
                      <span class="ellipsis">{i.label}{#if i.note} <span class="muted note">{i.note}</span>{/if}</span>
                      <span class="val">{fmt(i.count)}</span>
                    </span>
                    <span class="track"><span class="fill" style:width="{(i.count / listMax) * 100}%" style:background={WHICH_COLORS[which]}></span></span>
                  </button>
                {/if}
              </li>
            {/each}
          </ul>
        {:else}
          <p class="muted small">
            {#if tab === 1 && !data.cities_db && !data.cities.length}{t('Städte gibt es nur mit einer Stadt-Datenbank (')}<span class="mono">TESSERACT_GEOIP_AUTO=dbip-city</span>).
            {:else if tab === 2 && !data.asn_db && !data.asns.length}{t('Netzbetreiber gibt es nur mit einer ASN-Datenbank (')}<span class="mono">TESSERACT_GEOIP_AUTO=dbip+asn</span>).
            {:else if country && tab > 0}{t('Keine {0} für {1} im Zeitraum.', tab === 1 ? t('Städte') : t('Netzbetreiber'), countryName(country))}
            {:else}{t('Keine Anfragen mit bekannter Herkunft im Zeitraum.')}{/if}
          </p>
        {/if}
      </section>
    </div>
  {/if}
</AppShell>

<style>
  .detail {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border);
  }
  .detail-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .detail h2 {
    margin: 0;
    font-size: 18px;
  }
  .clear {
    width: 28px;
    height: 28px;
    border-radius: var(--radius);
    border: 1px solid var(--border-input);
    background: transparent;
    color: var(--text-muted);
    font-size: 16px;
    line-height: 1;
    cursor: pointer;
  }
  .clear:hover {
    color: var(--text);
  }
  .detail dl {
    margin: 0;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  .detail dt {
    font-size: 12px;
    color: var(--text-muted);
  }
  .detail dd {
    margin: 0;
    font-size: 18px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .detail dd.warn {
    color: var(--warn-text);
  }
  .eyebrow {
    font-size: 11px;
    color: var(--text-muted);
  }
  .hosts {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 13px;
  }
  .hosts li {
    display: flex;
    justify-content: space-between;
    gap: 10px;
  }
  .pick {
    display: block;
    width: calc(100% + 12px);
    padding: 4px 6px;
    margin: -4px -6px;
    border: 0;
    border-radius: 6px;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .pick .bar-top {
    display: flex;
  }
  .pick .track,
  .pick .fill {
    display: block;
  }
  .pick:hover {
    background: var(--surface-hover);
  }
  .pick.on {
    background: var(--surface-raised);
  }
  .ips {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 13px;
  }
  .ips li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    align-items: center;
    gap: 8px;
  }
  .warn-text {
    color: var(--warn-text);
  }
  .ban-btns {
    display: flex;
    gap: 4px;
  }
  .ban {
    min-height: 28px;
    padding: 0 8px;
    border-radius: var(--radius-sm);
    border: 1px solid var(--border-input);
    background: transparent;
    color: var(--text-soft);
    font: inherit;
    font-size: 12px;
    cursor: pointer;
  }
  .ban:hover {
    border-color: var(--bad);
    color: var(--bad-text);
  }
  .ban.armed {
    background: var(--bad-soft);
    border-color: var(--bad);
    color: var(--bad-text);
  }
  .as-table summary {
    cursor: pointer;
    font-size: 13px;
    color: var(--text-muted);
  }
  .as-table table {
    width: 100%;
    margin-top: 8px;
    border-collapse: collapse;
    font-size: 13px;
  }
  .as-table th,
  .as-table td {
    padding: 4px 6px;
    border-bottom: 1px solid var(--border);
    text-align: left;
  }
  .as-table .num {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .plain {
    border: 0;
    padding: 0;
    background: none;
    color: var(--accent-text);
    font: inherit;
    cursor: pointer;
  }
  .sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
  }
  .node-select {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--text-muted);
    font-size: 13px;
  }
  .layout {
    display: grid;
    grid-template-columns: minmax(0, 3fr) minmax(340px, 1fr);
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 1100px) {
    .layout {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .side {
    max-height: 760px;
    overflow: auto;
  }
  .small {
    font-size: 13px;
    margin: 0;
  }
  .tiny {
    font-size: 11px;
    margin: 0;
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
  .ellipsis {
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .note {
    font-size: 11px;
  }
  .val {
    font-variant-numeric: tabular-nums;
    flex-shrink: 0;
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
  }
</style>
