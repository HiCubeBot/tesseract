<script lang="ts">
  // „Wer fragt an?“: Arten (KI, Suche, Scanner …), Dienste, Firmen und Adressen.
  // Für Statistik › Absender (alle Hosts) und die Statistik eines Hosts.
  import { t } from '../i18n';
  import { api, countryName } from '../api';
  import { fmt, isSpan, logsHref, viewQuery, type View } from '../stats';
  import { session } from '../session.svelte';
  import Alert from './Alert.svelte';
  import BarList from './BarList.svelte';

  interface Sum {
    count: number;
    denied: number;
    addresses: number;
  }
  interface Address {
    ip: string;
    country: string | null;
    as_org: string | null;
    category: string;
    name: string;
    company: string | null;
    verified: boolean | null;
    flags: string[];
    count: number;
    denied: number;
  }
  interface Origins {
    total: number;
    categories: ({ key: string } & Sum)[];
    services: ({ category: string; name: string; company: string | null; verified: boolean | null } & Sum)[];
    companies: ({ name: string; category: string } & Sum)[];
    flags: ({ key: string; label: string } & Sum)[];
    addresses: Address[];
    labels: Record<string, string>;
    asn: boolean;
  }

  let { view, domain = '', node = '' }: { view: View; domain?: string; node?: string } = $props();

  let data = $state<Origins | null>(null);
  let error = $state('');
  /** gewählte Art, 'flagged' = auf einer Liste, leer = alle */
  let pick = $state('');

  $effect(() => {
    const q = `${viewQuery(view)}&domain=${encodeURIComponent(domain)}&node=${encodeURIComponent(node)}`;
    let stale = false;
    api.get<Origins>(`/stats/origins?${q}`).then(
      (d) => {
        if (stale) return;
        data = d;
        error = '';
      },
      (e) => {
        if (!stale) error = e instanceof Error ? e.message : String(e);
      }
    );
    return () => (stale = true);
  });

  const CATEGORY: Record<string, [string, string]> = {
    browser: [t('Browser'), t('Menschen mit Browser')],
    app: [t('Apps & Werkzeuge'), t('z. B. Nextcloud, Home Assistant, curl')],
    ai: [t('KI'), t('Crawler und Abrufe von KI-Diensten')],
    search: [t('Suchmaschinen'), t('z. B. Google, Bing')],
    seo: [t('SEO-Dienste'), t('z. B. Ahrefs, Semrush')],
    social: [t('Linkvorschau'), t('soziale Netze und Messenger')],
    monitoring: [t('Überwachung'), t('z. B. Uptime Kuma, Prometheus')],
    scanner: [t('Scanner'), t('suchen das Netz nach Diensten und Lücken ab')],
    fake: [t('Falsche Kennung'), t('geben sich als Bot aus, Adresse gehört aber nicht dazu')],
    bot: [t('Sonstige Bots'), t('unbekannt oder ohne Kennung')],
    datacenter: [t('Browser aus Rechenzentrum'), t('VPN oder Skript')]
  };
  const label = (k: string) => CATEGORY[k]?.[0] ?? k;
  const share = (n: number) => (data?.total ? Math.round((n / data.total) * 100) : 0);

  const flagged = $derived(data?.addresses.filter((a) => a.flags.length) ?? []);
  const services = $derived((data?.services ?? []).filter((s) => !pick || s.category === pick).slice(0, 12));
  const addresses = $derived(
    (pick === 'flagged' ? flagged : (data?.addresses ?? []).filter((a) => !pick || a.category === pick)).slice(0, 25)
  );
  const logsLink = (ip: string) => {
    const q = `ip:${ip}${domain ? ` host:${domain}` : ''}`;
    return isSpan(view) ? logsHref(view.from, view.to, q) : `#/logs?q=${encodeURIComponent(q)}`;
  };
  const verifiedText = (v: boolean | null) =>
    v === true ? t('bestätigt') : v === false ? t('Fälschung') : '';
  const toggle = (k: string) => (pick = pick === k ? '' : k);
</script>

{#if error}<Alert tone="bad" title={t('Einordnung nicht verfügbar')} text={error} />{/if}

{#if data}
  <section class="card" aria-labelledby="origins-title">
    <div class="row">
      <h2 id="origins-title">{t('Wer fragt an?')}</h2>
      <span class="spacer"></span>
      {#if session.isAdmin && !Object.keys(data.labels).length}
        <a class="small" href="#/settings-integrations">{t('IP-Listen einschalten')}</a>
      {/if}
    </div>
    {#if data.categories.length}
      <div class="cats">
        {#each data.categories as c (c.key)}
          <button type="button" class="cat" aria-pressed={pick === c.key} onclick={() => toggle(c.key)} title={CATEGORY[c.key]?.[1]}>
            <span class="cat-name">{label(c.key)}</span>
            <strong>{fmt(c.count)}</strong>
            <span class="muted tiny">{c.addresses === 1 ? t('{0} % · 1 Adresse', share(c.count)) : t('{0} % · {1} Adressen', share(c.count), fmt(c.addresses))}</span>
          </button>
        {/each}
        {#if flagged.length}
          <button type="button" class="cat bad" aria-pressed={pick === 'flagged'} onclick={() => toggle('flagged')} title={data.flags.map((f) => `${f.label}: ${f.addresses}`).join('\n')}>
            <span class="cat-name">{t('Auf Sperrlisten')}</span>
            <strong>{fmt(Math.max(...data.flags.map((f) => f.count)))}</strong>
            <span class="muted tiny">{data.flags.map((f) => f.label).join(', ')}</span>
          </button>
        {/if}
      </div>
      <p class="muted tiny">{t('Klick auf eine Art filtert die Listen darunter.')}</p>
    {:else}
      <p class="muted small">{t('Keine Anfragen im Zeitraum.')}</p>
    {/if}
  </section>

  {#if data.categories.length}
    <div class="lists">
      <section class="card">
        <h2>{t('Bots & Dienste')}</h2>
        <BarList
          items={services.map((s) => ({
            label: s.verified === false ? t('{0} (Fälschung)', s.name) : s.company && s.company !== s.name ? `${s.name} · ${s.company}` : s.name,
            value: s.count,
            note: [pick ? '' : label(s.category), s.verified ? t('bestätigt') : ''].filter(Boolean).join(' · ') || undefined
          }))}
          empty={t('Keine Bots oder Apps in dieser Auswahl.')}
        />
      </section>
      <section class="card">
        <h2>{t('Firmen & Netzbetreiber')}</h2>
        <BarList
          items={data.companies.filter((c) => !pick || c.category === pick).slice(0, 12).map((c) => ({
            label: c.name,
            value: c.count,
            note: pick ? undefined : label(c.category)
          }))}
          empty={data.asn ? t('Keine Daten im Zeitraum.') : t('Netzbetreiber brauchen die ASN-Datenbank (TESSERACT_GEOIP_AUTO=dbip+asn).')}
        />
      </section>
    </div>

    <section class="card">
      <h2>{pick === 'flagged' ? t('Adressen auf Sperrlisten') : pick ? t('Adressen: {0}', label(pick)) : t('Häufigste Adressen')}</h2>
      <ul class="ips">
        {#each addresses as a (a.ip)}
          <li>
            <div class="who">
              <a class="mono" href={logsLink(a.ip)}>{a.ip}</a>
              <span class="muted tiny">{[a.country ? countryName(a.country) : '', a.as_org].filter(Boolean).join(' · ') || t('Herkunft unbekannt')}</span>
            </div>
            <div class="tags">
              <span class="tag" class:warn={a.category === 'fake' || a.category === 'scanner'}>{label(a.category)}</span>
              {#if a.name}<span class="small">{a.name}{a.verified === null ? '' : ` · ${verifiedText(a.verified)}`}</span>{/if}
              {#each a.flags as f (f)}<span class="tag bad">{data.labels[f] ?? f}</span>{/each}
            </div>
            <span class="num">
              {fmt(a.count)}
              {#if a.denied}<span class="warn-text tiny">{t('{0} abgelehnt', fmt(a.denied))}</span>{/if}
            </span>
          </li>
        {:else}
          <li class="muted small">{t('Keine Adressen in dieser Auswahl.')}</li>
        {/each}
      </ul>
    </section>
  {/if}
{:else if !error}
  <p class="muted">{t('Lädt …')}</p>
{/if}

<style>
  h2 {
    margin: 0;
    font-size: 15px;
    font-weight: 600;
  }
  .spacer {
    flex: 1;
  }
  .small {
    font-size: 13px;
  }
  .tiny {
    font-size: 12px;
    margin: 0;
  }
  .cats {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(135px, 1fr));
    gap: 10px;
  }
  .cat {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
    padding: 10px 12px;
    text-align: left;
    font: inherit;
    color: var(--text);
    background: transparent;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    cursor: pointer;
  }
  .cat:hover {
    background: var(--surface-hover);
  }
  .cat[aria-pressed='true'] {
    border-color: var(--accent);
    box-shadow: inset 0 0 0 1px var(--accent);
  }
  .cat strong {
    font-size: 18px;
    font-variant-numeric: tabular-nums;
  }
  .cat-name {
    font-size: 13px;
  }
  .cat.bad .cat-name {
    color: var(--bad-text);
  }
  .lists {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 14px;
    align-items: start;
  }
  .ips {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .ips li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr) 100px;
    align-items: center;
    gap: 6px 14px;
    padding: 8px 0;
    border-top: 1px solid var(--border);
  }
  .ips li:first-child {
    border-top: none;
  }
  .who {
    display: flex;
    flex-direction: column;
    min-width: 0;
    font-size: 13px;
  }
  .who > * {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .tags {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .tag {
    padding: 2px 8px;
    border-radius: var(--radius-pill);
    background: var(--surface-hover);
    font-size: 12px;
    white-space: nowrap;
  }
  .tag.warn {
    color: var(--warn-text);
  }
  .tag.bad {
    color: var(--bad-text);
  }
  .warn-text {
    color: var(--warn-text);
  }
  .num {
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    font-size: 13px;
    font-variant-numeric: tabular-nums;
  }
  @media (max-width: 800px) {
    .lists {
      grid-template-columns: minmax(0, 1fr);
    }
    .ips li {
      grid-template-columns: minmax(0, 1fr) auto;
    }
    .tags {
      grid-column: 1 / -1;
      order: 1;
    }
  }
</style>
