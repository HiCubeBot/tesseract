<script lang="ts">
  import { t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import Button from '../lib/components/Button.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import SegmentedControl from '../lib/components/SegmentedControl.svelte';
  import Icon from '../lib/components/Icon.svelte';
  import ChipInput from '../lib/components/ChipInput.svelte';
  import Toggle from '../lib/components/Toggle.svelte';
  import AreaEditor from '../lib/components/AreaEditor.svelte';
  import NetRuleEditor from '../lib/components/NetRuleEditor.svelte';
  import HostHeader from '../lib/components/HostHeader.svelte';
  import RobotsEditor from '../lib/components/RobotsEditor.svelte';
  import {
    api,
    type GeneralSettings,
    type Group,
    type Host,
    type HostInput,
    type HostSaved,
    IP_MODES,
    LOGIN_FACTORS,
    type IpList,
    type IpMode,
    type Person,
    WAF_MODES,
    type WafMode,
    wafRuleHref
  } from '../lib/api';
  import { toInput } from '../lib/hosts';
  import { reportApply } from '../lib/nodes';

  let { params = {} }: { params?: Record<string, string> } = $props();
  const hostId = $derived(Number(params.id));

  let host = $state<Host | null>(null);
  let form = $state<HostInput | null>(null);
  let error = $state('');
  let saving = $state(false);
  let newRule = $state('');
  let robotsInvalid = $state(false);

  const modes: WafMode[] = ['off', 'detect', 'block'];
  let modeIndex = $state(0);
  const ipModes: IpMode[] = ['off', 'block', 'allow'];
  let ipIndex = $state(0);
  let ipLists = $state<IpList[]>([]);
  let autheliaUrl = $state('');
  let anubisUrl = $state('');
  let groups = $state<Group[]>([]);
  let persons = $state<Person[]>([]);
  // Host-Anmeldung: neues Passwort (leer = unverändert), sichtbar nach „Erzeugen“
  let newPassword = $state('');
  let showPassword = $state(false);
  const LOGIN_HOURS = [1, 12, 24, 168, 720];

  async function load() {
    try {
      let general: GeneralSettings;
      [host, ipLists, general, groups, persons] = await Promise.all([
        api.get<Host>(`/hosts/${hostId}`),
        api.get<IpList[]>('/ip-lists'),
        api.get<GeneralSettings>('/settings/general'),
        api.get<Group[]>('/groups'),
        api.get<Person[]>('/persons')
      ]);
      autheliaUrl = general.authelia_url;
      anubisUrl = general.anubis_url;
      form = toInput(host);
      newPassword = '';
      showPassword = false;
      modeIndex = modes.indexOf(host.waf_mode);
      ipIndex = ipModes.indexOf(host.ip_mode);
      error = '';
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  $effect(() => {
    if (form) form.waf_mode = modes[modeIndex];
  });
  $effect(() => {
    if (form) form.ip_mode = ipModes[ipIndex];
  });

  const KEYS = [
    'waf_mode',
    'waf_paranoia',
    'waf_exclusions',
    'ip_mode',
    'ip_entries',
    'ip_list_ids',
    'authelia',
    'login',
    'login_hours',
    'login_password_required',
    'login_factor',
    'login_passkey_hardware',
    'areas',
    'networks',
    'net_rules_enabled',
    'net_rules',
    'robots',
    'robots_paths',
    'robots_sitemap',
    'robots_text',
    'bot_protection',
    'bot_paths',
    'bot_exempt'
  ] as const;
  const areasInvalid = $derived(!!form && form.areas.some((a) => !a.paths.length));
  // Sicherheit je nach Netz: jedes eigene Netz mit Name und Bereich, jede Regel mit Netz
  const netsInvalid = $derived(
    !!form &&
      (form.networks.some((n) => !n.name.trim() || !n.entries.length) ||
        new Set(form.networks.map((n) => n.name.trim())).size !== form.networks.length ||
        (form.net_rules_enabled && form.net_rules.some((r) => !r.list_ids.length && !r.own_networks.length)))
  );
  const pick = (o: Record<string, unknown>) => JSON.stringify(KEYS.map((k) => o[k]));
  const dirty = $derived(!!host && !!form && (pick(form) !== pick(toInput(host)) || newPassword !== ''));
  const loginUsed = $derived(!!form && (form.login || form.areas.some((a) => a.login)));
  const passwordShort = $derived(newPassword !== '' && newPassword.length < 8);
  const passwordMissing = $derived(
    loginUsed && !!form?.login_password_required && !host?.login_password_set && !newPassword
  );
  // Anmeldeweg: gemeinsames Passwort und/oder ein Faktor der Person (TOTP, Passkey)
  const loginFactorInvalid = $derived(!!form && loginUsed && !form.login_password_required && form.login_factor === 'none');
  const usesPasskey = $derived(!!form && (form.login_factor === 'passkey' || form.login_factor === 'any'));
  const loginSummary = $derived(
    !form
      ? ''
      : [form.login_password_required ? t('Passwort') : '', form.login_factor !== 'none' ? LOGIN_FACTORS[form.login_factor] : '']
          .filter(Boolean)
          .join(' + ')
  );

  function hoursLabel(h: number): string {
    if (h % 24 === 0) return h === 24 ? t('1 Tag') : t('{0} Tage', h / 24);
    return h === 1 ? t('1 Stunde') : t('{0} Stunden', h);
  }

  function generatePassword() {
    const alphabet = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    newPassword = Array.from(bytes, (b) => alphabet[b % alphabet.length]).join('');
    showPassword = true;
  }
  const ipEmpty = $derived(!!form && form.ip_mode === 'allow' && !form.ip_entries.length && !form.ip_list_ids.length);

  function addRule() {
    if (!form) return;
    const id = Number(newRule.trim());
    if (!Number.isInteger(id) || id < 1) return;
    if (!form.waf_exclusions.includes(id)) form.waf_exclusions = [...form.waf_exclusions, id].sort((a, b) => a - b);
    newRule = '';
  }

  async function save() {
    if (!form || !host) return;
    saving = true;
    try {
      const r = await api.put<HostSaved>(`/hosts/${host.id}`, {
        ...form,
        login_password: newPassword || null,
        comment: 'Sicherheit'
      });
      reportApply(r.apply, r.host.domain, r.dns);
      await load();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      saving = false;
    }
  }

  const steps = $derived(
    host
      ? [
          { label: t('Intern'), on: host.internal, note: host.internal ? t('nur LAN/VPN') : t('aus') },
          {
            label: t('Netz-Regeln'),
            on: form?.net_rules_enabled ?? host.net_rules_enabled,
            note: (form?.net_rules_enabled ?? host.net_rules_enabled) ? t('{0} + alle anderen', (form?.net_rules ?? host.net_rules).length) : t('aus')
          },
          { label: t('IP-Filter'), on: (form?.ip_mode ?? host.ip_mode) !== 'off', note: IP_MODES[form?.ip_mode ?? host.ip_mode] },
          {
            label: t('Zertifikat'),
            on: host.access === 'mtls' || host.paths.length > 0,
            note: host.access === 'mtls' ? 'mTLS' : host.paths.length ? t('einzelne Pfade') : t('aus')
          },
          { label: t('Coraza WAF'), on: (form?.waf_mode ?? host.waf_mode) !== 'off', note: WAF_MODES[form?.waf_mode ?? host.waf_mode] },
          {
            label: t('Bot-Schutz'),
            on: form?.bot_protection ?? host.bot_protection,
            note: (form?.bot_protection ?? host.bot_protection) ? t('Anubis') : t('aus')
          },
          { label: t('Authelia'), on: form?.authelia ?? host.authelia, note: (form?.authelia ?? host.authelia) ? t('Login') : t('aus') },
          {
            label: t('Anmeldung'),
            on: form?.login ?? host.login,
            note: (form?.login ?? host.login) ? loginSummary : t('aus')
          },
          { label: t('Dienst'), on: true, note: `${host.upstream_host}:${host.upstream_port}` }
        ]
      : []
  );
</script>

<AppShell active="hosts">
  <HostHeader
    {hostId}
    {host}
    tab="security"
    {dirty}
    onChange={(h) => {
      host = h;
      if (form) form.enabled = h.enabled;
    }}
  />

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}

  {#if host && form}
    <section class="card" aria-labelledby="flow-title">
      <h2 id="flow-title">{t('Weg einer Anfrage')}</h2>
      <ol class="flow">
        {#each steps as s, i (s.label)}
          <li class:on={s.on}>
            <span class="step-label">{s.label}</span>
            <span class="muted small">{s.note}</span>
          </li>
          {#if i < steps.length - 1}<li class="arrow" aria-hidden="true"><Icon d="M5 12h14M13 6l6 6l-6 6" size={14} /></li>{/if}
        {/each}
      </ol>
    </section>

    <section class="card" aria-labelledby="waf-title">
      <div class="row">
        <h2 id="waf-title">{t('Coraza WAF')}</h2>
        <span class="muted small">{t('OWASP Core Rule Set')}</span>
      </div>
      <SegmentedControl groupLabel={t('WAF-Modus')} options={modes.map((m) => WAF_MODES[m])} bind:selected={modeIndex} />
      <p class="muted small">
        {#if form.waf_mode === 'off'}
          {t('Keine Prüfung der Anfragen.')}
        {:else if form.waf_mode === 'detect'}
          {t('Angriffe werden erkannt und protokolliert, aber nicht blockiert – gut zum Testen neuer Dienste.')}
        {:else}
          {t('Erkannte Angriffe werden mit „403“ abgewiesen und kommen nie beim Dienst an.')}
        {/if}
      </p>

      <div class="grid2">
        <label class="field">
          {t('Paranoia-Level')}
          <select class="input" bind:value={form.waf_paranoia} disabled={form.waf_mode === 'off'}>
            <option value={1}>{t('1 · Standard, kaum Fehlalarme')}</option>
            <option value={2}>{t('2 · strenger')}</option>
            <option value={3}>{t('3 · sehr streng')}</option>
            <option value={4}>{t('4 · maximal, viele Fehlalarme')}</option>
          </select>
        </label>
      </div>

      <fieldset>
        <legend>{t('Regel-Ausnahmen für Fehlalarme dieses Dienstes')}</legend>
        {#if form.waf_exclusions.length}
          <ul class="rules">
            {#each form.waf_exclusions as id (id)}
              <li>
                <a class="mono" href={wafRuleHref(id)}><code>{id}</code></a>
                <button
                  type="button"
                  aria-label={t('Ausnahme {0} entfernen', id)}
                  onclick={() => form && (form.waf_exclusions = form.waf_exclusions.filter((r) => r !== id))}
                >
                  <Icon name="close" size={12} strokeWidth={2.5} />
                </button>
              </li>
            {/each}
          </ul>
        {/if}
        <form class="row" onsubmit={(e) => (e.preventDefault(), addRule())}>
          <input class="input mono rule-input" inputmode="numeric" placeholder="942100" aria-label={t('Regel-ID')} bind:value={newRule} disabled={form.waf_mode === 'off'} />
          <Button type="submit" variant="secondary" size="sm" icon="plus" label={t('Ausnahme')} disabled={form.waf_mode === 'off' || !newRule.trim()} />
        </form>
        <span class="muted small">{t('Die Regel-ID steht im Log beim jeweiligen Treffer (z. B. 942100 = SQL-Injection erkannt).')}</span>
      </fieldset>
    </section>

    <section class="card" aria-labelledby="ip-title">
      <h2 id="ip-title">{t('IP-Filter')}</h2>
      <SegmentedControl groupLabel={t('IP-Filter-Modus')} options={ipModes.map((m) => IP_MODES[m])} bind:selected={ipIndex} />
      <p class="muted small">
        {#if form.ip_mode === 'off'}
          {t('Alle IPs dürfen (weitere Regeln wie Zertifikat und WAF gelten trotzdem).')}
        {:else if form.ip_mode === 'block'}
          {t('Anfragen von diesen IPs/Netzen werden sofort mit „403“ abgewiesen.')}
        {:else}
          {t('Nur diese IPs/Netze kommen durch – alle anderen bekommen „403“.')}
        {/if}
      </p>
      {#if form.ip_mode !== 'off'}
        <div class="field">
          {t('IP, Netz (CIDR) – auch mehrere auf einmal einfügen')}
          <ChipInput bind:values={form.ip_entries} label={t('IP oder Netz hinzufügen')} placeholder="192.168.178.0/24" />
        </div>
        {#if ipLists.length}
          <fieldset>
            <legend>{t('Netze')}</legend>
            <div class="chips">
              {#each ipLists as l (l.id)}
                <label class="chip" class:on={form.ip_list_ids.includes(l.id)}>
                  <input type="checkbox" value={l.id} bind:group={form.ip_list_ids} />{l.name}
                  <span class="muted tiny">{l.entries.length}</span>
                </label>
              {/each}
            </div>
          </fieldset>
        {/if}
        <span class="muted small">{t('Netze verwaltest du unter')} <a href="#/settings-integrations">{t('Einstellungen › Integrationen')}</a>.</span>
        {#if ipEmpty}<p class="field-error">{t('„Nur erlauben“ braucht mindestens einen Eintrag.')}</p>{/if}
      {/if}
    </section>


    <section class="card" aria-labelledby="bot-title">
      <h2 id="bot-title">{t('Bot-Schutz (Anubis)')}</h2>
      {#if anubisUrl}
        <Toggle
          label={t('Bot-Schutz einschalten')}
          description={t('Browser lösen vor dem Dienst eine kurze Rechenaufgabe (Proof-of-Work) – Besucher merken davon kaum etwas, Scraper und KI-Crawler werden teuer oder abgewiesen. Läuft nach der WAF, vor Authelia.')}
          bind:checked={form.bot_protection}
        />
        {#if form.bot_protection}
          <div class="field">
            {t('Nur unter diesen Pfaden (leer = ganzer Host)')}
            <ChipInput label={t('Pfad hinzufügen')} bind:values={form.bot_paths} placeholder="/blog" />
          </div>
          <div class="field">
            {t('Nie unter diesen Pfaden – Apps, APIs, WebDAV, Feeds')}
            <ChipInput label={t('Pfad hinzufügen')} bind:values={form.bot_exempt} placeholder="/api" />
          </div>
          <p class="muted small">
            {t('Ohne Prüfung kommen außerdem durch: Geräte mit freigegebenem Zertifikat, interne Netze und erwünschte Bots – beides unter Einstellungen › Integrationen. Apps ohne Browser (z. B. Bitwarden, Home Assistant) brauchen eine Ausnahme für ihre Pfade.')}
          </p>
        {/if}
      {:else}
        <p class="muted small">
          {t('Noch keine Anubis-Instanz eingetragen –')}
          <a href="#/settings-integrations">{t('Einstellungen › Integrationen')}</a>.
        </p>
      {/if}
    </section>

    <section class="card" aria-labelledby="auth-title">
      <h2 id="auth-title">{t('Authelia')}</h2>
      {#if autheliaUrl}
        <Toggle
          label={t('Login über Authelia')}
          description={t('Vor dem Dienst erscheint das Authelia-Login ({0}). Nutzer, Regeln und Zwei-Faktor pflegst du in Authelia selbst.', autheliaUrl)}
          bind:checked={form.authelia}
        />
        <p class="muted small">{t('Ergänzt Zertifikat und WAF – die laufen vorher. Für die Tesseract-Oberfläche wird Authelia nicht verwendet.')}</p>
      {:else}
        <p class="muted small">
          {t('Noch keine Authelia-Instanz eingetragen –')}
          <a href="#/settings-integrations">{t('Einstellungen › Integrationen')}</a>.
        </p>
      {/if}
    </section>

    <section class="card" aria-labelledby="login-title">
      <h2 id="login-title">{t('Host-Anmeldung')}</h2>
      <Toggle
        label={t('Anmeldung durch Tesseract')}
        description={t('Vor dem Dienst fragt Tesseract nach einem Passwort und/oder einem Faktor der Person (TOTP, Passkey, Hardware-Token) – ohne Authelia und ohne Gerätezertifikat. Gut, um eine Seite schnell mit jemandem zu teilen.')}
        bind:checked={form.login}
      />
      {#if loginUsed}
        <div class="grid2">
          <label class="check">
            <input type="checkbox" bind:checked={form.login_password_required} />
            {t('Gemeinsames Passwort verlangen')}
          </label>
          <label class="field">
            {t('Faktor der Person')}
            <select class="input" bind:value={form.login_factor}>
              {#each Object.entries(LOGIN_FACTORS) as [k, v] (k)}<option value={k}>{v}</option>{/each}
            </select>
          </label>
        </div>
        {#if loginFactorInvalid}<p class="field-error">{t('Passwort oder einen Faktor der Person wählen.')}</p>{/if}
        {#if form.login_factor !== 'none'}
          <p class="muted small">
            {t('TOTP und Passkeys gehören zur Person und gelten für alle Hosts. Anmelden dürfen die Personen, die für diesen Host freigegeben sind (Host › Zugriff, derzeit {0}); sie richten ihre Faktoren über einen Einrichtungslink unter Nutzer › Person ein. Wer sich einmal mit einem Faktor angemeldet hat, kommt auf diesem Gerät auch an anderen Hosts mit diesem Faktor ohne neue Eingabe weiter.', host.granted_persons)}
          </p>
          {#if !host.granted_persons}<p class="field-error">{t('Noch keine Person freigegeben – dann kann sich niemand anmelden.')}</p>{/if}
          {#if !form.login_password_required && form.login_factor !== 'passkey'}
            <p class="muted small">{t('Ohne Passwort reicht der Code allein. Besser zusätzlich ein Passwort verlangen.')}</p>
          {/if}
        {/if}
        {#if usesPasskey}
          <label class="check">
            <input type="checkbox" bind:checked={form.login_passkey_hardware} />
            {t('Nur Hardware-Token (gerätegebundene Schlüssel wie YubiKey, keine synchronisierten Passkeys)')}
          </label>
        {/if}
        <div class="grid2">
          {#if form.login_password_required}
          <label class="field">
            {host.login_password_set ? t('Neues Passwort (leer = unverändert)') : t('Passwort')}
            <span class="pw-row">
              <input
                class="input mono"
                type={showPassword ? 'text' : 'password'}
                autocomplete="new-password"
                minlength="8"
                maxlength="256"
                bind:value={newPassword}
              />
              <Button variant="secondary" size="sm" label={t('Erzeugen')} onClick={generatePassword} />
            </span>
          </label>
          {/if}
          <label class="field">
            {t('Angemeldet bleiben')}
            <select class="input" bind:value={form.login_hours}>
              {#each LOGIN_HOURS as h (h)}<option value={h}>{hoursLabel(h)}</option>{/each}
            </select>
          </label>
        </div>
        {#if passwordShort}<p class="field-error">{t('Das Passwort braucht mindestens 8 Zeichen.')}</p>{/if}
        {#if passwordMissing}<p class="field-error">{t('Für die Anmeldung ein Passwort festlegen.')}</p>{/if}
        <p class="muted small">
          {t('Das Passwort gilt nur für diesen Host und wird nur als Hash gespeichert. Ein neues Passwort beendet alle Anmeldungen. Nach 5 Fehlversuchen pro IP ist 15 Minuten Pause, Fehlversuche zählen für die Auto-Sperre.')}
        </p>
        {#if host.login}
          <p class="muted small">
            {t('Laufende Anmeldungen: {0}', host.login_sessions)} ·
            {t('Abmelden über')} <code>https://{host.domain.replace('*.', 'name.')}/.tesseract/auth/logout</code>
          </p>
        {/if}
      {/if}
    </section>

    <section class="card" aria-labelledby="robots-title">
      <h2 id="robots-title">robots.txt</h2>
      <p class="muted small">
        {t('Caddy beantwortet')} <code>/robots.txt</code> {t('selbst – noch vor Zertifikat und WAF, der Dienst muss nichts dafür tun. Crawler müssen sich nicht daran halten; gegen hartnäckige Bots helfen WAF, IP-Filter und Zertifikat.')}
      </p>
      <RobotsEditor bind:value={form} {hostId} bind:invalid={robotsInvalid} />
    </section>

    <section class="card" aria-labelledby="nets-title">
      <h2 id="nets-title">{t('Sicherheit je nach Netz')}</h2>
      <Toggle
        label={t('Je nach Netz unterschiedlich (Erweitert)')}
        description={t('Z. B. aus dem Heimnetz ohne Zertifikat und WAF nur protokollierend, aus dem Gäste-VLAN nur mit Zertifikat, aus dem Internet mit Zertifikat und WAF blockierend. Maßgeblich ist die Client-IP (hinter vertrauenswürdigen Proxys die weitergereichte).')}
        bind:checked={form.net_rules_enabled}
      />
      {#if form.net_rules_enabled}
        <NetRuleEditor
          bind:rules={form.net_rules}
          bind:networks={form.networks}
          lists={ipLists}
          {groups}
          {persons}
          autheliaAvailable={!!autheliaUrl}
          loginAvailable={form.login_password_required ? host.login_password_set || newPassword.length >= 8 : form.login_factor !== 'none'}
        />
        <p class="muted small">
          {t('Ohne Zertifikatspflicht in einem Netz fragt Caddy beim Verbindungsaufbau nur noch nach einem Zertifikat und prüft es pro Anfrage („403“ statt Abbruch). Bereiche gelten in jeder Regel weiter. Im Log steht, welche Regel gegriffen hat.')}
        </p>
      {/if}
    </section>

    <section class="card" aria-labelledby="areas-title">
      <h2 id="areas-title">{t('Bereiche')}</h2>
      <p class="muted small">
        {t('Pfade mit abweichenden Regeln, z. B.')} <code>/api</code> {t('ohne WAF-Blockade,')} <code>/admin</code> {t('nur für Ben per Zertifikat oder')} <code>/.well-known</code> {t('öffentlich.')}
      </p>
      <AreaEditor bind:areas={form.areas} {groups} {persons} {ipLists} autheliaAvailable={!!autheliaUrl} />
    </section>

    <div class="row sticky">
      <Button
        label={saving ? t('Überträgt …') : t('Speichern & übertragen')}
        disabled={!dirty || saving || ipEmpty || areasInvalid || netsInvalid || robotsInvalid || passwordShort || passwordMissing || loginFactorInvalid}
        onClick={save}
      />
      <Button variant="secondary" label={t('Verwerfen')} disabled={!dirty || saving} onClick={load} />
      {#if dirty}<span class="muted small">{t('Ungespeicherte Änderungen')}</span>{/if}
    </div>
  {/if}
</AppShell>

<style>
  .pw-row {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .pw-row .input {
    flex: 1;
    min-width: 0;
  }
  h2 {
    margin: 0;
    font-size: 16px;
  }
  .small {
    font-size: 12px;
    margin: 0;
    line-height: 1.5;
  }
  .flow {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }
  .flow li:not(.arrow) {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 8px 12px;
    border-radius: var(--radius);
    background: var(--bg);
    border: 1px solid var(--border-input);
    opacity: 0.6;
  }
  .flow li.on {
    opacity: 1;
    border-color: var(--accent);
  }
  .step-label {
    font-weight: 600;
    font-size: 13px;
  }
  .arrow {
    color: var(--text-muted);
  }
  .grid2 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 320px));
    gap: 12px;
  }
  fieldset {
    margin: 0;
    padding: 0;
    border: none;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  legend {
    padding: 0;
    margin-bottom: 8px;
    font-size: 13px;
    color: var(--text-muted);
  }
  .rules {
    margin: 0;
    padding: 0;
    list-style: none;
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .rules li {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 0 4px 0 10px;
    min-height: 32px;
    border-radius: var(--radius-pill);
    background: var(--surface-raised);
    font-size: 13px;
  }
  .rules button {
    width: 26px;
    height: 26px;
    border: none;
    border-radius: 50%;
    background: transparent;
    color: var(--text-muted);
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
  }
  .rule-input {
    max-width: 160px;
  }
  .tiny {
    font-size: 11px;
  }
  code {
    font-family: var(--font-mono);
    color: var(--text-soft);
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
  .sticky {
    position: sticky;
    bottom: 0;
    padding: 12px 0;
    background: var(--bg);
    border-top: 1px solid var(--border);
    z-index: 5;
  }
</style>
