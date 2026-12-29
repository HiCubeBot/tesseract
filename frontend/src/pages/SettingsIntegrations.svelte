<script lang="ts">
  import { t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import SettingsTabs from '../lib/components/SettingsTabs.svelte';
  import Button from '../lib/components/Button.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import ChipInput from '../lib/components/ChipInput.svelte';
  import IpListEditor from '../lib/components/IpListEditor.svelte';
  import BansCard from '../lib/components/BansCard.svelte';
  import Toggle from '../lib/components/Toggle.svelte';
  import IpFeedsCard from '../lib/components/IpFeedsCard.svelte';
  import DockerCard from '../lib/components/DockerCard.svelte';
  import DnsZonesCard from '../lib/components/DnsZonesCard.svelte';
  import { api, WAF_MODES, type GeneralSettings, type IpList, type WafMode } from '../lib/api';
  import { toasts } from '../lib/toast.svelte';

  let general = $state<GeneralSettings | null>(null);
  let ipLists = $state<IpList[]>([]);
  let error = $state('');
  let saving = $state(false);

  async function load() {
    try {
      [general, ipLists] = await Promise.all([
        api.get<GeneralSettings>('/settings/general'),
        api.get<IpList[]>('/ip-lists')
      ]);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  async function save(e: SubmitEvent) {
    e.preventDefault();
    if (!general) return;
    saving = true;
    try {
      general = await api.put<GeneralSettings>('/settings/general', {
        acme_email: general.acme_email || null,
        waf_default_mode: general.waf_default_mode,
        waf_default_paranoia: Number(general.waf_default_paranoia),
        controller_waf_mode: general.controller_waf_mode,
        trusted_proxies: general.trusted_proxies,
        trusted_proxy_list_ids: general.trusted_proxy_list_ids,
        authelia_url: general.authelia_url,
        authelia_headers: general.authelia_headers,
        anubis_url: general.anubis_url,
        preview_url: general.preview_url,
        bot_allow_agents: general.bot_allow_agents,
        bot_skip_internal: general.bot_skip_internal,
        autoban_enabled: general.autoban_enabled,
        autoban_hits: Number(general.autoban_hits),
        autoban_window_minutes: Number(general.autoban_window_minutes),
        autoban_hours: Number(general.autoban_hours),
        autoban_exempt: general.autoban_exempt,
        internal_networks: general.internal_networks,
        internal_list_ids: general.internal_list_ids,
        wildcard_certs: general.wildcard_certs
      });
      ipLists = await api.get<IpList[]>('/ip-lists');
      toasts.show('ok', t('Gespeichert.'));
    } catch (err) {
      error = err instanceof Error ? err.message : String(err);
    } finally {
      saving = false;
    }
  }

  // über die .env festgelegt: hier gesperrt, der nächste Start überschriebe die Änderung
  const locked = (key: string) => general?.env_managed.includes(key) ?? false;

  const modes = Object.entries(WAF_MODES) as [WafMode, string][];

  let cfToken = $state('');
  let cfSaving = $state(false);

  async function saveToken(token: string) {
    if (!general) return;
    cfSaving = true;
    try {
      general = await api.put<GeneralSettings>('/settings/general', {
        acme_email: general.acme_email || null,
        waf_default_mode: general.waf_default_mode,
        waf_default_paranoia: Number(general.waf_default_paranoia),
        controller_waf_mode: general.controller_waf_mode,
        trusted_proxies: general.trusted_proxies,
        trusted_proxy_list_ids: general.trusted_proxy_list_ids,
        authelia_url: general.authelia_url,
        authelia_headers: general.authelia_headers,
        cloudflare_token: token
      });
      cfToken = '';
      toasts.show('ok', token ? t('Cloudflare-Token gespeichert.') : t('Cloudflare-Token gelöscht.'));
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      cfSaving = false;
    }
  }

  let testing = $state(false);
  let testResult = $state<{ ok: boolean; detail: string } | null>(null);

  async function testAuthelia() {
    testing = true;
    try {
      testResult = await api.post<{ ok: boolean; detail: string }>('/settings/authelia/test');
    } catch (e) {
      testResult = { ok: false, detail: e instanceof Error ? e.message : String(e) };
    } finally {
      testing = false;
    }
  }
</script>

<AppShell active="settings">
  <PageHeader title={t('Einstellungen')} subtitle={t('Externe Dienste und Caddy-Module, die Hosts nutzen können.')} />
  <SettingsTabs current="#/settings-integrations" />
  {#if general?.env_managed.length}
    <Alert
      tone="info"
      title={t('Teilweise über die .env festgelegt')}
      text={t('{0} – kommt aus der Umgebung und wird bei jedem Start gesetzt. Änderungen hier gelten nur bis zum nächsten Neustart.', general.env_managed.join(', '))}
    />
  {/if}

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}

  {#if general}
    <form class="card" onsubmit={save} aria-labelledby="waf-title">
      <h2 id="waf-title">{t('Coraza WAF · Standards')}</h2>
      <div class="grid">
        <label class="field">
          {t('Modus für neue Hosts')}
          <select class="input" bind:value={general.waf_default_mode}>
            {#each modes as [k, v] (k)}<option value={k}>{v}</option>{/each}
          </select>
        </label>
        <label class="field">
          {t('Paranoia-Level für neue Hosts')}
          <select class="input" bind:value={general.waf_default_paranoia}>
            {#each [1, 2, 3, 4] as l (l)}<option value={l}>{l}</option>{/each}
          </select>
        </label>
        <label class="field">
          {t('WAF für die Tesseract-Oberfläche')}
          <select class="input" bind:value={general.controller_waf_mode}>
            {#each modes as [k, v] (k)}<option value={k}>{v}</option>{/each}
          </select>
        </label>
      </div>
      <div class="autoban">
        <Toggle
          label={t('Auto-Sperre')}
          description={t('IP für {0} h sperren nach {1} WAF-Treffern in {2} Min. – vor allen Hosts, die Oberfläche bleibt erreichbar.', general.autoban_hours, general.autoban_hits, general.autoban_window_minutes)}
          bind:checked={general.autoban_enabled}
        />
        {#if general.autoban_enabled}
          <div class="grid">
            <label class="field">{t('Treffer')}<input class="input" type="number" min="1" bind:value={general.autoban_hits} /></label>
            <label class="field">{t('in Minuten')}<input class="input" type="number" min="1" max="1440" bind:value={general.autoban_window_minutes} /></label>
            <label class="field">{t('sperren für Stunden')}<input class="input" type="number" min="1" bind:value={general.autoban_hours} /></label>
          </div>
          <div class="field">
            {t('Nie automatisch sperren (z. B. eigenes Netz)')}
            <ChipInput bind:values={general.autoban_exempt} label={t('Ausnahme hinzufügen')} placeholder="192.168.178.0/24" />
          </div>
          {#if !general.autoban_log_ready}
            <Alert tone="warn" title={t('Kein WAF-Log angebunden')} text={t('Der Controller liest keine Treffer – TESSERACT_CADDY_WAF_LOG und TESSERACT_WAF_LOG_PATH setzen (im Compose-Stack schon eingerichtet).')} />
          {/if}
        {/if}
      </div>
      <p class="muted small">
        {t('Bestehende Hosts behalten ihre Einstellung – die änderst du pro Host unter „Sicherheit“. Empfehlung: neue Dienste erst „nur protokollieren“, nach ein paar Tagen ohne Fehlalarme auf „Blockieren“.')}
      </p>
      <div class="row"><Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} /></div>
    </form>

    <form class="card" onsubmit={save} aria-labelledby="internal-title">
      <h2 id="internal-title">{t('Interne Netze')}</h2>
      <p class="muted small">
        {t('Netze für Hosts mit „Nur aus internen Netzen“ – typisch dein LAN und das Netz deines VPNs. Geprüft wird die echte Verbindungs-IP. Für den Zugriff von innen braucht es Split-DNS: dein interner DNS-Server zeigt auf die LAN-IP des Proxys.')}
      </p>
      <div class="field">
        {t('Netze')}
        <ChipInput bind:values={general.internal_networks} label={t('Internes Netz hinzufügen')} placeholder="192.168.178.0/24" disabled={locked('internal_networks')} />
        {#if locked('internal_networks')}
          <p class="muted small">{t('Festgelegt über {0} in der .env – dort ändern und neu starten.', 'TESSERACT_INTERNAL_NETWORKS')}</p>
        {/if}
      </div>
      {#if ipLists.length}
        <div class="chips">
          {#each ipLists as l (l.id)}
            <label class="chip" class:on={general.internal_list_ids.includes(l.id)}>
              <input type="checkbox" value={l.id} bind:group={general.internal_list_ids} />{t('Netz „{0}“', l.name)}
            </label>
          {/each}
        </div>
      {/if}
      <div class="row"><Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} /></div>
    </form>

    <BansCard />

    <section class="card" aria-labelledby="lists-title">
      <h2 id="lists-title">{t('Netze')}</h2>
      <p class="muted small">{t('Benannte Netze mit Notiz, z. B. „Heimnetz“, „IoT“ oder „WireGuard“ – ein Netz kann mehrere Bereiche haben. Du nutzt sie im IP-Filter der Hosts, für vertrauenswürdige Proxys, interne Netze und „Sicherheit je nach Netz“. Netze nur für einen Host legst du am Host an.')}</p>
      <IpListEditor lists={ipLists} onChange={load} />
    </section>

    <form class="card" onsubmit={save} aria-labelledby="proxy-title">
      <h2 id="proxy-title">{t('Vertrauenswürdige Proxys')}</h2>
      <p class="muted small">
        {t('Steht ein Proxy wie Cloudflare vor Caddy, sieht Caddy sonst nur dessen IP. Nur von diesen Netzen wird')}
        <code>X-Forwarded-For</code> {t('als echte Client-IP übernommen – wichtig für IP-Filter und Logs. Ohne Eintrag: direkte Verbindung.')}
      </p>
      <div class="field">
        {t('Netze')}
        <ChipInput bind:values={general.trusted_proxies} label={t('Proxy-Netz hinzufügen')} placeholder="10.0.0.0/8" disabled={locked('trusted_proxies')} />
        {#if locked('trusted_proxies')}
          <p class="muted small">{t('Festgelegt über {0} in der .env – dort ändern und neu starten.', 'TESSERACT_TRUSTED_PROXIES')}</p>
        {/if}
      </div>
      {#if ipLists.length}
        <fieldset>
          <legend>{t('Netze')}</legend>
          <div class="chips">
            {#each ipLists as l (l.id)}
              <label class="chip" class:on={general.trusted_proxy_list_ids.includes(l.id)}>
                <input type="checkbox" value={l.id} bind:group={general.trusted_proxy_list_ids} />{t('Netz „{0}“', l.name)}
              </label>
            {/each}
          </div>
        </fieldset>
      {/if}
      <div class="row"><Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} /></div>
    </form>

    <form class="card" onsubmit={(e) => (e.preventDefault(), saveToken(cfToken))} aria-labelledby="dns-title">
      <h2 id="dns-title">{t('DNS-01 über Cloudflare')}</h2>
      <p class="muted small">
        {t('Damit holt Caddy Zertifikate auch ohne offenen Port 80 und für Wildcard-Hosts (')}<code>*.beispiel.de</code>{t('). Nötig ist ein API-Token mit dem Rechten „Zone · Zone · Lesen“ und „Zone · DNS · Bearbeiten“ für deine Zone. Er wird verschlüsselt gespeichert und nie wieder angezeigt.')}
      </p>
      {#if general.env_managed.includes('cloudflare_token')}
        <p class="muted small">
          {t('Der Token kommt aus')} <code>TESSERACT_CLOUDFLARE_TOKEN</code> {t('in der')} <code>.env</code> {t('– dort ändern und neu starten. Auch die Tesseract-Oberfläche holt ihr Zertifikat damit per DNS-01.')}
        </p>
      {:else}
      <label class="field">
        {t('API-Token {0}', general.cloudflare_token_set ? t('· hinterlegt') : '')}
        <input
          class="input mono"
          type="password"
          autocomplete="off"
          placeholder={general.cloudflare_token_set ? t('neuen Token eintragen, um ihn zu ersetzen') : t('Token einfügen')}
          bind:value={cfToken}
        />
      </label>
      <div class="row">
        <Button type="submit" label={cfSaving ? t('Speichert …') : t('Token speichern')} disabled={cfSaving || !cfToken.trim()} />
        {#if general.cloudflare_token_set}
          <Button variant="ghost" label={t('Token löschen')} disabled={cfSaving} onClick={() => saveToken('')} />
        {/if}
      </div>
      {/if}
    </form>

    <DnsZonesCard />

    <form class="card" onsubmit={save} aria-labelledby="wild-title">
      <h2 id="wild-title">{t('Geteilte Wildcard-Zertifikate')}</h2>
      <p class="muted small">
        {t('Ein Zertifikat wie')} <code>*.home.beispiel.de</code> {t('wird einmal per DNS-01 geholt und für alle Hosts genutzt, die genau eine Ebene darunter liegen (z. B.')} <code>grafana.home.beispiel.de</code>{t('). Weniger Zertifikate – und die einzelnen Hostnamen tauchen nicht in den öffentlichen Certificate-Transparency-Logs auf.')}
      </p>
      {#if general.cloudflare_token_set}
        <div class="field">
          {t('Wildcard-Domains')}
          <ChipInput bind:values={general.wildcard_certs} label={t('Wildcard hinzufügen')} placeholder="*.home.beispiel.de" />
        </div>
        <div class="row"><Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} /></div>
      {:else}
        <p class="muted small">{t('Braucht DNS-01 – erst oben den Cloudflare-Token eintragen.')}</p>
      {/if}
    </form>

    <DockerCard />

    <form class="card" onsubmit={save} aria-labelledby="anubis-title">
      <h2 id="anubis-title">{t('Bot-Schutz (Anubis)')}</h2>
      <p class="muted small">
        {t('Anubis stellt Browsern vor dem Dienst eine kurze Rechenaufgabe und hält so KI-Crawler und Scraper fern. Ein Anubis je Node prüft für alle Hosts – starten mit')}
        <code>docker compose --profile anubis up -d</code>{t(', einschalten je Host unter Sicherheit.')}
      </p>
      <label class="field">
        {t('Adresse von Anubis (vom Node aus, leer = aus)')}
        <input class="input mono" placeholder="http://anubis:8923" bind:value={general.anubis_url} />
      </label>
      <Toggle
        label={t('Interne Netze ohne Prüfung')}
        description={t('Anfragen aus den internen Netzen (oben) kommen ohne Rechenaufgabe durch.')}
        bind:checked={general.bot_skip_internal}
      />
      <div class="field">
        {t('Erwünschte Bots (Teil des User-Agents, ohne Prüfung)')}
        <ChipInput bind:values={general.bot_allow_agents} label={t('Bot hinzufügen')} placeholder={'Uptime-Kuma'} mono={false} />
        <span class="muted small">{t('Bekannte Suchmaschinen lässt Anubis schon von sich aus durch; der User-Agent lässt sich fälschen.')}</span>
      </div>
      <div class="row">
        <Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} />
      </div>
    </form>

    <IpFeedsCard />

    <form class="card" onsubmit={save} aria-labelledby="preview-title">
      <h2 id="preview-title">{t('Vorschaubilder')}</h2>
      <p class="muted small">
        {t('Zeigt unter Host › Allgemein ein Bild des Dienstes, täglich erneuert. Der Dienst dafür (Gotenberg) startet mit')}
        <code>docker compose --profile preview up -d</code>{t(' – auf jedem Node, dessen Hosts ein Bild bekommen sollen.')}
      </p>
      <label class="field">
        {t('Adresse von Gotenberg (vom Controller aus, leer = aus)')}
        <input class="input mono" placeholder="http://gotenberg:3000" bind:value={general.preview_url} />
      </label>
      <div class="row"><Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} /></div>
    </form>

    <form class="card" onsubmit={save} aria-labelledby="authelia-title">
      <h2 id="authelia-title">{t('Authelia')}</h2>
      <p class="muted small">
        {t('Optionales Login vor einzelnen Hosts. Nutzer, Gruppen und Regeln (ein/zwei Faktoren) pflegst du in Authelia. Tesseract richtet nur die Weiterleitung ein – die Tesseract-Oberfläche selbst nutzt Authelia nicht.')}
      </p>
      <label class="field">
        {t('Adresse der Authelia-Instanz (vom Node aus)')}
        <input class="input mono" placeholder={t('http://authelia:9091 oder https://auth.beispiel.de')} bind:value={general.authelia_url} />
      </label>
      <div class="field">
        {t('An den Dienst weitergereichte Header')}
        <ChipInput bind:values={general.authelia_headers} label={t('Header hinzufügen')} placeholder={t('Remote-User')} />
      </div>
      <div class="row">
        <Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} />
        <Button variant="secondary" label={testing ? t('Prüft …') : t('Verbindung testen')} disabled={testing || !general.authelia_url} onClick={testAuthelia} />
        {#if testResult}
          <span class="small" class:ok={testResult.ok} class:bad={!testResult.ok}>{testResult.detail}</span>
        {/if}
      </div>
      <p class="muted small">{t('Getestet wird vom Controller aus; erst speichern, dann testen.')}</p>
    </form>
  {/if}
</AppShell>

<style>
  h2 {
    margin: 0;
    font-size: 16px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 12px;
  }
  .small {
    font-size: 12px;
    margin: 0;
    line-height: 1.5;
  }
  .ok {
    color: var(--ok-text);
  }
  .autoban {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--border);
  }
  .bad {
    color: var(--bad-text);
  }
  code {
    font-family: var(--font-mono);
    color: var(--text-soft);
  }
  fieldset {
    margin: 0;
    padding: 0;
    border: none;
  }
  legend {
    padding: 0;
    margin-bottom: 8px;
    font-size: 13px;
    color: var(--text-muted);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 34px;
    padding: 0 12px;
    border-radius: var(--radius-pill);
    background: var(--surface-raised);
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
  }
  .chip.on {
    background: var(--accent-soft);
    color: var(--accent-text);
  }
  .chip input {
    margin: 0;
    accent-color: var(--accent);
  }
</style>
