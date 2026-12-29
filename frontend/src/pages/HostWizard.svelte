<script lang="ts">
  import { t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import Button from '../lib/components/Button.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import HostForm from '../lib/components/HostForm.svelte';
  import CheckList from '../lib/components/CheckList.svelte';
  import AccessForm from '../lib/components/AccessForm.svelte';
  import {
    api,
    coveringWildcard,
    type CAStatus,
    type CustomCert,
    type Check,
    type DnsZone,
    type GeneralSettings,
    type Group,
    type HostInput,
    type HostSaved,
    type NodeInfo,
    type Person
  } from '../lib/api';
  import { emptyHost, upstreamLabel } from '../lib/hosts';
  import { reportApply } from '../lib/nodes';
  import { router } from '../lib/router.svelte';

  let nodes = $state<NodeInfo[]>([]);
  let host = $state<HostInput>(emptyHost());
  let step = $state(1);
  let checks = $state<Check[]>([]);
  let checking = $state(false);
  let preview = $state<unknown>(null);
  let error = $state('');
  let saving = $state(false);
  let showJson = $state(false);

  let groups = $state<Group[]>([]);
  let persons = $state<Person[]>([]);
  let caConfigured = $state(false);
  let dnsAvailable = $state(false);
  let internalAvailable = $state(false);
  let wildcards = $state<string[]>([]);
  let customCerts = $state<CustomCert[]>([]);
  api.get<CustomCert[]>('/custom-certs').then((c) => (customCerts = c), () => {});
  let dnsZones = $state<DnsZone[]>([]);
  api.get<{ zones: DnsZone[]; token_set: boolean }>('/settings/dns-zones').then(
    (r) => (dnsZones = r.token_set ? r.zones : []),
    () => {}
  );

  api.get<NodeInfo[]>('/nodes').then((n) => {
    nodes = n;
    if (!host.node_id && n.length) host.node_id = n[0].id;
  });
  Promise.all([
    api.get<Group[]>('/groups'),
    api.get<Person[]>('/persons'),
    api.get<CAStatus>('/ca'),
    api.get<GeneralSettings>('/settings/general')
  ]).then(([g, p, c, s]) => {
    groups = g;
    persons = p;
    caConfigured = c.configured;
    dnsAvailable = s.cloudflare_token_set;
    wildcards = s.wildcard_certs;
    internalAvailable = s.internal_networks.length > 0 || s.internal_list_ids.length > 0;
  });

  const grantNames = $derived([
    ...groups.filter((g) => host.grant_group_ids.includes(g.id)).map((g) => t('Gruppe {0}', g.name)),
    ...persons.filter((p) => host.grant_person_ids.includes(p.id)).map((p) => p.name)
  ]);

  const steps = [t('Domain & Ziel'), 'Zugriff', t('Prüfen & übertragen')];

  // Prüfungen automatisch, kurz nach der letzten Eingabe
  let timer: ReturnType<typeof setTimeout> | undefined;
  let seq = 0;
  $effect(() => {
    const body = {
      domain: host.domain,
      node_id: host.node_id,
      upstream_host: host.upstream_host,
      upstream_port: Number(host.upstream_port) || null,
      dns_type: host.dns_type,
      dns_target: host.dns_target
    };
    clearTimeout(timer);
    if (!body.domain.trim()) {
      checks = [];
      return;
    }
    timer = setTimeout(async () => {
      const mine = ++seq;
      checking = true;
      try {
        const result = await api.post<Check[]>('/hosts/check', body);
        if (mine === seq) checks = result;
      } catch {
        /* Prüfungen sind nur Hinweise */
      } finally {
        if (mine === seq) checking = false;
      }
    }, 500);
  });

  const blocking = $derived(checks.some((c) => c.status === 'bad'));
  const step1Valid = $derived(
    host.domain.trim() !== '' &&
      host.upstream_host.trim() !== '' &&
      Number(host.upstream_port) >= 1 &&
      Number(host.upstream_port) <= 65535 &&
      !!host.node_id &&
      !blocking
  );
  const nodeName = $derived(nodes.find((n) => n.id === host.node_id)?.name ?? '–');
  const domain = $derived(host.domain.trim().toLowerCase().replace(/\.$/, ''));
  const localName = $derived(
    domain === 'localhost' ||
      /\.(localhost|local|internal|lan|home|home\.arpa|intern|corp|test)$/.test(domain) ||
      /^[\d.]+$|:/.test(domain)
  );

  async function goTo(n: number) {
    error = '';
    if (n === 3) {
      try {
        preview = await api.post('/hosts/preview', { ...host, upstream_port: Number(host.upstream_port) });
      } catch (e) {
        error = e instanceof Error ? e.message : String(e);
        return;
      }
    }
    step = n;
  }

  async function create(draft: boolean) {
    saving = true;
    error = '';
    try {
      const r = await api.post<HostSaved>('/hosts', {
        ...host,
        draft,
        upstream_port: Number(host.upstream_port)
      });
      reportApply(r.apply, r.host.domain, r.dns);
      router.go(`hosts/${r.host.id}`);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      saving = false;
    }
  }
</script>

<AppShell active="hosts">
  <header class="head">
    <div class="titles">
      <a href="#/hosts" class="crumb">{t('← Proxy-Hosts')}</a>
      <h1>{t('Host anlegen')}</h1>
    </div>
    <ol aria-label={t('Schritte')} class="steps">
      {#each steps as label, i (label)}
        {@const n = i + 1}
        <li aria-current={n === step ? 'step' : undefined} class:on={n === step} class:done={n < step}>
          <span class="num">{n < step ? '✓' : n}</span>{label}
        </li>
      {/each}
    </ol>
  </header>

  {#if error}<Alert tone="bad" title={t('Das hat nicht geklappt')} text={error} />{/if}

  {#if step === 1}
    <div class="layout">
      <section class="card main" aria-label={t('Domain und Ziel')}>
        <HostForm bind:value={host} {nodes} {dnsAvailable} {wildcards} {customCerts} {dnsZones} />
      </section>
      <aside class="card side" aria-label={t('Automatische Prüfungen')}>
        <h2>{t('Vorab geprüft')}</h2>
        <CheckList {checks} busy={checking} onPort={(p) => (host.upstream_port = p)} />
      </aside>
    </div>
    <footer class="row">
      <Button variant="secondary" label={t('Abbrechen')} href="#/hosts" />
      <span class="spacer"></span>
      <Button label={t('Weiter: Zugriff')} disabled={!step1Valid} onClick={() => goTo(2)} />
    </footer>
  {:else if step === 2}
    <section class="card" aria-labelledby="access-title">
      <h2 id="access-title">{t('Wer darf zugreifen?')}</h2>
      <AccessForm bind:value={host} {groups} {persons} {caConfigured} {internalAvailable} />
    </section>
    <footer class="row">
      <Button variant="secondary" label={t('Zurück')} onClick={() => goTo(1)} />
      <span class="spacer"></span>
      <Button label={t('Weiter: Prüfen')} onClick={() => goTo(3)} />
    </footer>
  {:else}
    <div class="layout">
      <section class="card main" aria-labelledby="sum-title">
        <h2 id="sum-title">{t('Zusammenfassung')}</h2>
        <dl class="summary">
          <dt>{t('Domain')}</dt><dd class="mono">{domain}</dd>
          <dt>{t('Ziel')}</dt><dd class="mono">{upstreamLabel(host)}</dd>
          <dt>{t('Node')}</dt><dd>{nodeName}</dd>
          <dt>{t('Zertifikat')}</dt>
          <dd>
            {#if localName}{t('lokales Zertifikat von Caddy')}
            {:else if dnsAvailable && coveringWildcard(host.domain, wildcards)}{t('geteiltes Wildcard-Zertifikat {0}', coveringWildcard(host.domain, wildcards))}
            {:else}{t('Let\'s Encrypt · {0}', host.tls_challenge === 'dns' ? t('DNS-01 (Cloudflare)') : 'HTTP-01')}{/if}
          </dd>
          <dt>{t('Zugriff')}</dt>
          <dd>
            {host.internal ? t('Nur intern · ') : ''}{host.access === 'mtls' ? t('Nur mit Zertifikat') : host.internal ? t('ohne Zertifikat') : t('Öffentlich')}
            {#if host.paths.length}
              · {host.access === 'mtls' ? t('öffentlich') : t('geschützt')}: <span class="mono">{host.paths.join(', ')}</span>
            {/if}
          </dd>
          {#if host.access === 'mtls' || host.paths.length}
            <dt>{t('Freigegeben für')}</dt><dd>{grantNames.join(', ') || 'niemand'}</dd>
            <dt>{t('Ohne Zertifikat')}</dt><dd>{host.no_cert_action === 'hint' ? t('Hinweisseite') : t('Verbindung ablehnen')}</dd>
          {/if}
          <dt>{t('DNS-Eintrag')}</dt>
          <dd>
            {#if host.dns_type}
              {t('{0} bei Cloudflare{1}{2}', host.dns_type === 'cname' ? 'CNAME' : 'A/AAAA', host.dns_target ? ` → ${host.dns_target}` : t(' (Standard der Domain)'), host.dns_proxied
                ? t(' · über den Proxy')
                : '')}
            {:else}{t('nicht automatisch')}{/if}
          </dd>
          <dt>{t('Optionen')}</dt>
          <dd>
            {[
              host.force_https && t('HTTP → HTTPS'),
              host.websockets ? t('WebSockets') : t('keine WebSockets'),
              host.compression && 'Kompression'
            ]
              .filter(Boolean)
              .join(' · ')}
          </dd>
        </dl>
        <button type="button" class="link" onclick={() => (showJson = !showJson)} aria-expanded={showJson}>
          {showJson ? t('Caddy-Route ausblenden') : t('Als JSON (Caddy-Route) ansehen')}
        </button>
        {#if showJson}<pre class="code">{JSON.stringify(preview, null, 2)}</pre>{/if}
      </section>
      <aside class="card side" aria-label={t('Prüfungen')}>
        <h2>{t('Prüfungen')}</h2>
        <CheckList {checks} busy={checking} />
        <p class="muted small">{t('Wird an')} <strong>{nodeName}</strong> {t('übertragen.')}</p>
      </aside>
    </div>
    <footer class="row">
      <Button variant="secondary" label={t('Zurück')} onClick={() => goTo(2)} />
      <span class="spacer"></span>
      <Button variant="secondary" label={t('Als Entwurf speichern')} disabled={saving || blocking} onClick={() => create(true)} />
      <Button label={saving ? t('Überträgt …') : t('Anlegen & übertragen')} disabled={saving || blocking} onClick={() => create(false)} />
    </footer>
  {/if}
</AppShell>

<style>
  .head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }
  .titles {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .crumb {
    font-size: 13px;
    font-weight: 500;
    text-decoration: none;
  }
  h1 {
    margin: 0;
    font-size: 26px;
    letter-spacing: -0.02em;
  }
  .steps {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .steps li {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    min-height: 36px;
    padding: 0 14px 0 6px;
    border-radius: var(--radius-pill);
    font-size: 13px;
    font-weight: 500;
    color: var(--text-muted);
  }
  .steps li.on {
    background: var(--surface-raised);
    color: var(--text);
  }
  .num {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    font-weight: 700;
    border: 1px solid var(--border-dashed);
  }
  .on .num {
    background: var(--text);
    color: var(--bg);
    border-color: var(--text);
  }
  .done .num {
    background: rgba(76, 195, 138, 0.18);
    color: var(--ok-text);
    border-color: transparent;
  }
  .layout {
    display: flex;
    flex-wrap: wrap;
    gap: 20px;
    align-items: flex-start;
  }
  .main {
    flex: 999 1 560px;
    padding: 22px 24px;
  }
  .side {
    flex: 1 1 320px;
  }
  .summary {
    margin: 0;
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 10px 20px;
  }
  dt {
    color: var(--text-muted);
  }
  dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .link {
    align-self: flex-start;
    padding: 0;
    border: none;
    background: none;
    color: var(--accent-text);
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }
  .small {
    font-size: 13px;
    margin: 0;
  }
</style>
