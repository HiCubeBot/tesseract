<script lang="ts">
  // Einstellungen › Datenschutz (#72): Checkliste, empfohlene Werte mit Vorschau, Bestätigungen
  import { t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import SettingsTabs from '../lib/components/SettingsTabs.svelte';
  import Button from '../lib/components/Button.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import StatusPill from '../lib/components/StatusPill.svelte';
  import { api, formatDate } from '../lib/api';
  import { fmt } from '../lib/stats';
  import { toasts } from '../lib/toast.svelte';

  type Value = number | string | boolean;
  type Key = 'logs_days' | 'logfile_days' | 'ip_days' | 'query' | 'visitors' | 'audit_days' | 'external_short_ip' | 'locations';
  type CheckKey = Key | 'external_days' | 'backup';
  type Manual = 'policy' | 'informed' | 'contracts' | 'records';
  type Values = Record<Key, Value>;

  interface State {
    checks: { key: CheckKey; state: 'ok' | 'open' | 'check'; value: Value | null }[];
    manual: Manual[];
    confirmed: Record<string, { at: string; by: string; note: string }>;
    values: Values;
    recommended: Partial<Values>;
    targets: Values;
    locked: Key[];
    logs_external: boolean;
    third_parties: { key: string; target: string }[];
    logfile_by_size: string[];
  }

  interface Change {
    key: Key;
    from: Value;
    to: Value;
    effect: '' | 'delete' | 'shorten';
    count: number;
  }

  let st = $state<State | null>(null);
  let form = $state<Values | null>(null);
  let error = $state('');

  function take(s: State) {
    st = s;
    form = { ...s.values };
  }

  api.get<State>('/privacy').then(take, (e) => (error = e instanceof Error ? e.message : String(e)));

  const days = (v: Value | null) => (v ? t('{0} Tage', Number(v)) : t('ohne Frist'));

  const QUERY: Record<string, string> = {
    keep: t('vollständig speichern'),
    mask: t('Werte durch *** ersetzen'),
    remove: t('ganz weglassen')
  };
  const VISITORS: Record<string, string> = { ip: t('mit voller Adresse'), hmac: t('mit Kennung statt Adresse') };

  const LABELS: Record<Key, string> = {
    logs_days: t('Logs aufbewahren'),
    logfile_days: t('Log-Dateien von Caddy aufbewahren'),
    ip_days: t('IP-Adressen kürzen nach'),
    query: t('Parameter in Adressen (alles nach dem ?)'),
    visitors: t('Besucher zählen'),
    audit_days: t('Audit-Log aufbewahren'),
    external_short_ip: t('IP-Adressen für den externen Log-Speicher kürzen'),
    locations: t('Standorte der Geräte')
  };

  function show(key: Key, v: Value): string {
    if (key === 'query') return QUERY[String(v)];
    if (key === 'visitors') return VISITORS[String(v)];
    if (key === 'locations') return v ? t('an') : t('aus');
    if (key === 'external_short_ip') return v ? t('ja') : t('nein');
    if (key === 'ip_days' && !v) return t('nie');
    return days(v as number);
  }

  const CHECKS: Record<CheckKey, { title: string; text: string; href?: string; link?: string }> = {
    logs_days: { title: t('Logs haben eine kurze Frist'), text: t('Zugriffs-Logs enthalten IP-Adressen, aufgerufene Seiten und Geräte. Tageswerte der Statistik bleiben ohne Personenbezug erhalten.') },
    logfile_days: { title: t('Log-Dateien von Caddy haben eine Frist'), text: t('Caddy schreibt dieselben Angaben in Dateien auf jedem Node. Ohne Frist bleiben sie liegen, bis sie groß genug zum Wechseln sind.') },
    ip_days: { title: t('IP-Adressen werden gekürzt'), text: t('Nach der Frist fällt der letzte Teil weg (203.0.113.57 → 203.0.113.0). Vorher braucht Tesseract die volle Adresse für Auto-Sperre, WAF und Anmelde-Bremse. Suche und Absender-Auswertung werden für ältere Einträge ungenauer.') },
    query: { title: t('Adressen enthalten keine Eingaben'), text: t('Hinter dem ? stehen oft Suchbegriffe, E-Mail-Adressen oder Tokens. Für die Fehlersuche bleiben die Namen der Parameter erhalten.') },
    visitors: { title: t('Besucher werden ohne Adresse gezählt'), text: t('Für „verschiedene Adressen“ genügt eine Kennung. Ihr Schlüssel wechselt jeden Monat, danach bleibt nur die Anzahl. Wer in zwei Monaten kommt, zählt zweimal.') },
    audit_days: { title: t('Das Audit-Log hat eine Frist'), text: t('Es enthält Namen und IP-Adressen. Gelöscht werden immer die ältesten Einträge; die Prüfsummenkette bleibt prüfbar.') },
    external_short_ip: { title: t('Der externe Log-Speicher bekommt gekürzte Adressen'), text: t('Dort lassen sich Einträge später nicht mehr ändern. Liest die Statistik aus diesem Speicher, sieht auch sie nur gekürzte Adressen.') },
    locations: { title: t('Standorte sind aus oder bewusst an'), text: t('Tesseract leitet aus der IP-Adresse ab, von wo eine Person zugreift. Aus heißt auch: keine Warnung bei auffälligem Ortswechsel.') },
    external_days: { title: t('Der externe Log-Speicher hat eine Frist'), text: t('Sie steht in der .env des Log-Speichers, Tesseract kann sie weder lesen noch ändern. Zeile eintragen, Container neu starten, dann bestätigen.') },
    backup: { title: t('Backups sind verschlüsselt und begrenzt'), text: t('Backups von Tesseract sind immer verschlüsselt. Gelöschte Daten stecken darin, bis das Backup selbst gelöscht ist.'), href: '#/settings-backup', link: t('Backup einstellen') }
  };

  const MANUAL: Record<Manual, { title: string; text: string }> = {
    policy: { title: t('Datenschutzerklärung nennt die Protokollierung'), text: t('Welche Daten, wofür, auf welcher Rechtsgrundlage und wie lange – für jede öffentlich erreichbare Seite.') },
    informed: { title: t('Nutzer sind informiert'), text: t('Wer ein Gerätezertifikat bekommt, weiß, was protokolliert wird. In Firmen sind Betriebsrat und Datenschutzbeauftragter eingebunden.') },
    contracts: { title: t('Verträge zur Auftragsverarbeitung liegen vor'), text: t('Mit allen Dritten aus der Liste unten, die personenbezogene Daten bekommen, auch mit dem Anbieter des Servers.') },
    records: { title: t('Verzeichnis der Verarbeitungstätigkeiten ist aktuell'), text: t('Tesseract steht darin mit Zweck, Datenarten, Empfängern und Fristen.') }
  };

  const PARTIES: Record<string, { name: string; text: string }> = {
    cloudflare: { name: t('Cloudflare'), text: t('DNS-Einträge und Zertifikate; bei eingeschaltetem Proxy der gesamte Verkehr') },
    ntfy: { name: t('ntfy'), text: t('Benachrichtigungen, je nach Ereignis mit Namen und IP-Adressen') },
    email: { name: t('E-Mail-Server'), text: t('Benachrichtigungen, je nach Ereignis mit Namen und IP-Adressen') },
    webhook: { name: t('Webhook'), text: t('Benachrichtigungen, je nach Ereignis mit Namen und IP-Adressen') },
    logstore: { name: t('Log-Speicher'), text: t('alle Zugriffs-Logs mit Personen und Geräten') },
    s3: { name: t('S3-Speicher'), text: t('verschlüsselte Backups') },
    restic: { name: t('Restic'), text: t('verschlüsselte Backups') },
    git: { name: t('Git'), text: t('Einstellungen der Hosts mit den Namen freigegebener Personen') },
    oidc: { name: t('Anmeldung per SSO'), text: t('Anmeldungen der Admins') },
    ldap: { name: 'LDAP', text: t('liefert Namen, E-Mail-Adressen und Gruppen') },
    ip_feeds: { name: t('IP-Listen'), text: t('nur Abruf, keine Besucherdaten') },
    geoip: { name: t('GeoIP'), text: t('nur Abruf, keine Besucherdaten') }
  };

  const TONES = { ok: 'ok', open: 'warn', check: 'neutral' } as const;
  const STATES = { ok: t('erfüllt'), open: t('offen'), check: t('selbst prüfen') };

  const open = $derived(
    st ? st.checks.filter((c) => c.state !== 'ok').length + st.manual.filter((k) => !st!.confirmed[k]).length : 0
  );
  const total = $derived(st ? st.checks.length + st.manual.length : 0);

  // ---------- Vorschau und Anwenden ----------

  let dialog = $state<HTMLDialogElement>();
  let plan = $state<Change[]>([]);
  let picked = $state<Key[]>([]);
  let agreed = $state(false);
  let busy = $state(false);
  let dialogError = $state('');
  const chosen = $derived(plan.filter((c) => picked.includes(c.key)));
  const destructive = $derived(chosen.some((c) => c.count > 0));

  const NUMBERS: Key[] = ['logs_days', 'logfile_days', 'ip_days', 'audit_days'];

  async function openPreview(values: Partial<Values>) {
    const changes = Object.fromEntries(
      (Object.entries(values) as [Key, Value][])
        .filter(([k]) => !st!.locked.includes(k))
        .map(([k, v]) => [k, NUMBERS.includes(k) ? Number(v) : v])
    );
    busy = true;
    dialogError = '';
    try {
      plan = await api.post<Change[]>('/privacy/preview', changes);
      if (!plan.length) {
        toasts.show('info', t('Keine Änderungen.'));
        return;
      }
      picked = plan.map((c) => c.key);
      agreed = false;
      dialog?.showModal();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e), 10000);
    } finally {
      busy = false;
    }
  }

  async function apply(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    dialogError = '';
    try {
      const body = Object.fromEntries(chosen.map((c) => [c.key, c.to]));
      take(await api.post<State>('/privacy/apply', { ...body, confirm: agreed }));
      dialog?.close();
      toasts.show('ok', t('Datenschutz-Einstellungen angewendet.'));
    } catch (e2) {
      dialogError = e2 instanceof Error ? e2.message : String(e2);
    } finally {
      busy = false;
    }
  }

  function effect(c: Change): string {
    if (!c.count) return '';
    if (c.key === 'visitors') return t('{0} gespeicherte Adressen werden ersetzt', fmt(c.count));
    if (c.effect === 'shorten') return t('{0} Log-Einträge werden gekürzt', fmt(c.count));
    if (c.key === 'locations') return t('{0} Standort-Einträge werden gelöscht', fmt(c.count));
    if (c.key === 'audit_days') return t('{0} Einträge im Audit-Log werden gelöscht', fmt(c.count));
    return t('{0} Log-Einträge werden gelöscht', fmt(c.count));
  }

  // ---------- Bestätigen ----------

  let noteFor = $state<string | null>(null);
  let note = $state('');

  async function confirm(key: string, done: boolean) {
    try {
      const s = await api.put<State>(`/privacy/confirm/${key}`, { done, note: done ? note : '' });
      // Eingaben im Formular behalten
      st = s;
      noteFor = null;
      note = '';
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    }
  }

  const envLine = $derived(
    st?.checks.find((c) => c.key === 'external_days')?.value === 'victorialogs'
      ? `VICTORIALOGS_RETENTION=${st?.targets.logs_days}d`
      : `LOKI_RETENTION=${Number(st?.targets.logs_days ?? 14) * 24}h`
  );

  function copy(text: string) {
    navigator.clipboard?.writeText(text).then(() => toasts.show('ok', t('Kopiert.')));
  }
</script>

{#snippet confirmation(key: string)}
  {@const c = st?.confirmed[key]}
  {#if c}
    <p class="small">
      {t('Bestätigt am {0} von {1}', formatDate(c.at), c.by)}{c.note ? ` – ${c.note}` : ''}
      <button type="button" class="link" onclick={() => confirm(key, false)}>{t('Zurücknehmen')}</button>
    </p>
  {:else if noteFor === key}
    <form class="row" onsubmit={(e) => (e.preventDefault(), confirm(key, true))}>
      <input class="input note" maxlength="500" aria-label={t('Notiz')} placeholder={t('Notiz (optional), z. B. Version vom Mai')} bind:value={note} />
      <Button type="submit" size="sm" label={t('Bestätigen')} />
      <Button variant="ghost" size="sm" label={t('Abbrechen')} onClick={() => (noteFor = null)} />
    </form>
  {:else}
    <button type="button" class="link" onclick={() => ((noteFor = key), (note = ''))}>
      {key === 'locations' ? t('Bewusst eingeschaltet lassen') : t('Als erledigt bestätigen')}
    </button>
  {/if}
{/snippet}

<AppShell active="settings">
  <PageHeader title={t('Einstellungen')} subtitle={t('Welche personenbezogenen Daten Tesseract speichert und wie lange.')} />
  <SettingsTabs current="#/settings-privacy" />

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}

  {#if st && form}
    <Alert
      tone="info"
      title={t('Empfehlungen, keine Rechtsberatung')}
      text={t('Ob dein Betrieb die DSGVO einhält, hängt auch davon ab, wofür du Tesseract nutzt und was deine Dienste speichern. Diese Seite hilft bei dem Teil, den Tesseract selbst regelt.')}
    />

    <section class="card" aria-labelledby="check-title">
      <div class="row">
        <h2 id="check-title">{t('Checkliste')}</h2>
        <StatusPill tone={open ? 'warn' : 'ok'} label={open ? t('{0} von {1} offen', open, total) : t('alles erledigt')} />
        <span class="spacer"></span>
        {#if Object.keys(st.recommended).length}
          <Button icon="check" label={t('Empfohlene Einstellungen anwenden')} disabled={busy} onClick={() => openPreview(st!.recommended)} />
        {/if}
      </div>
      <ul>
        {#each st.checks as c (c.key)}
          {@const info = CHECKS[c.key]}
          <li>
            <div class="state"><StatusPill tone={TONES[c.state]} label={STATES[c.state]} /></div>
            <div class="what">
              <strong>{info.title}</strong>
              <p class="muted small">{info.text}</p>
              {#if c.key === 'external_days'}
                <p class="row"><code>{envLine}</code><Button variant="ghost" size="sm" icon="clipboard" label={t('Kopieren')} onClick={() => copy(envLine)} /></p>
                {#if st.logs_external}<p class="small">{t('Log-Ansicht und Statistik lesen aus diesem Speicher und reichen dann nur noch so weit zurück.')}</p>{/if}
                {@render confirmation('external_days')}
              {:else if c.key === 'backup'}
                <p class="small">
                  {c.value === null ? t('Noch kein Backup eingerichtet.') : t('Aufbewahrt werden {0} Backups, empfohlen sind höchstens 30.', Number(c.value))}
                  <a href={info.href}>{info.link}</a>
                </p>
              {:else}
                <p class="small">{t('Jetzt: {0}', show(c.key, c.value as Value))}{c.state === 'ok' ? '' : ` · ${t('empfohlen: {0}', show(c.key, st.targets[c.key]))}`}</p>
                {#if st.locked.includes(c.key) && c.state !== 'ok'}
                  <p class="row"><span class="small">{t('In der .env festgelegt, dort ändern:')}</span><code>TESSERACT_LOGS_DAYS={st.targets.logs_days}</code></p>
                {/if}
                {#if c.key === 'logfile_days' && st.logfile_by_size.length}
                  <p class="small">{t('Auf {0} ist keine Caddy-Version ab 2.11 bekannt. Dort wechselt die Datei nach 10 MB statt täglich und kann bei wenig Verkehr länger liegen.', st.logfile_by_size.join(', '))}</p>
                {/if}
                {#if c.key === 'locations' && c.value}{@render confirmation('locations')}{/if}
              {/if}
            </div>
          </li>
        {/each}
        {#each st.manual as k (k)}
          <li>
            <div class="state"><StatusPill tone={st.confirmed[k] ? 'ok' : 'neutral'} label={st.confirmed[k] ? t('bestätigt') : t('selbst prüfen')} /></div>
            <div class="what">
              <strong>{MANUAL[k].title}</strong>
              <p class="muted small">{MANUAL[k].text}</p>
              {@render confirmation(k)}
            </div>
          </li>
        {/each}
      </ul>
    </section>

    <form class="card" onsubmit={(e) => (e.preventDefault(), openPreview(form!))} aria-labelledby="set-title">
      <h2 id="set-title">{t('Eigene Werte')}</h2>
      <p class="muted small">{t('Gilt auch für vorhandene Daten. Vor dem Anwenden siehst du, was gelöscht oder gekürzt wird.')}</p>
      <div class="grid">
        <label class="field">{LABELS.logs_days} {t('(Tage)')}<input class="input" type="number" min="1" max="365" required disabled={st.locked.includes('logs_days')} bind:value={form.logs_days} /></label>
        <label class="field">{LABELS.logfile_days} {t('(Tage, 0 = ohne Frist)')}<input class="input" type="number" min="0" max="365" required bind:value={form.logfile_days} /></label>
        <label class="field">{LABELS.ip_days} {t('(Tage, 0 = nie)')}<input class="input" type="number" min="0" max="365" required bind:value={form.ip_days} /></label>
        <label class="field">{LABELS.audit_days} {t('(Tage, 0 = ohne Frist)')}<input class="input" type="number" min="0" max="3650" required bind:value={form.audit_days} /></label>
        <label class="field">{LABELS.query}
          <select class="input" bind:value={form.query}>{#each Object.entries(QUERY) as [k, v] (k)}<option value={k}>{v}</option>{/each}</select>
        </label>
        <label class="field">{LABELS.visitors}
          <select class="input" bind:value={form.visitors}>{#each Object.entries(VISITORS) as [k, v] (k)}<option value={k}>{v}</option>{/each}</select>
        </label>
      </div>
      <label class="check"><input type="checkbox" bind:checked={form.external_short_ip as boolean} />{LABELS.external_short_ip}</label>
      <label class="check"><input type="checkbox" bind:checked={form.locations as boolean} />{t('Standorte der Geräte ermitteln')}</label>
      <div class="row"><Button type="submit" label={busy ? t('Prüft …') : t('Vorschau')} disabled={busy} /></div>
    </form>

    <section class="card" aria-labelledby="third-title">
      <h2 id="third-title">{t('Verbindungen zu Dritten')}</h2>
      <p class="muted small">{t('Dienste außerhalb von Tesseract, die gerade eingerichtet sind. Dazu kommen Let’s Encrypt für Zertifikate und alles, was deine eigenen Dienste nutzen.')}</p>
      {#if st.third_parties.length}
        <ul class="parties">
          {#each st.third_parties as p (p.key)}
            <li><strong>{PARTIES[p.key]?.name ?? p.key}</strong>{#if p.target}<span class="mono small">{p.target}</span>{/if}<span class="muted small">{PARTIES[p.key]?.text}</span></li>
          {/each}
        </ul>
      {:else}
        <p class="small">{t('Keine eingerichtet.')}</p>
      {/if}
    </section>

    <section class="card" aria-labelledby="person-title">
      <h2 id="person-title">{t('Auskunft und Löschen')}</h2>
      <p class="muted small">{t('Unter Nutzer gibt es je Person eine Datei mit allen gespeicherten Daten. Beim Löschen lässt sich der Name auch aus dem Audit-Log entfernen.')}</p>
      <p class="small"><a href="#/users">{t('Zu den Nutzern')}</a></p>
    </section>
  {/if}
</AppShell>

<dialog bind:this={dialog} aria-labelledby="plan-title">
  <form onsubmit={apply}>
    <h2 id="plan-title">{t('Das ändert sich')}</h2>
    <ul class="plan">
      {#each plan as c (c.key)}
        <li>
          <label class="check">
            <input type="checkbox" value={c.key} bind:group={picked} />
            <span class="what">
              <strong>{LABELS[c.key]}</strong>
              <span class="small">{show(c.key, c.from)} → {show(c.key, c.to)}</span>
              {#if effect(c)}<span class="small effect">{effect(c)}</span>{/if}
            </span>
          </label>
        </li>
      {/each}
    </ul>
    {#if destructive}
      <Alert tone="warn" title={t('Lässt sich nicht rückgängig machen')} text={t('Lege vorher ein Backup an, wenn du die Daten noch brauchst. Alte Backups enthalten sie weiterhin, bis sie gelöscht sind.')} />
      <label class="check"><input type="checkbox" bind:checked={agreed} />{t('Ja, die genannten Daten löschen und kürzen')}</label>
    {/if}
    {#if dialogError}<p class="field-error" role="alert">{dialogError}</p>{/if}
    <div class="row">
      <span class="spacer"></span>
      <Button variant="ghost" label={t('Abbrechen')} onClick={() => dialog?.close()} />
      <Button type="submit" variant={destructive ? 'danger' : 'primary'} label={busy ? t('Wendet an …') : t('Anwenden')} disabled={busy || !chosen.length || (destructive && !agreed)} />
    </div>
  </form>
</dialog>

<style>
  h2 {
    margin: 0;
    font-size: 16px;
  }
  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .card > ul > li {
    display: grid;
    grid-template-columns: 120px minmax(0, 1fr);
    gap: 4px 16px;
    padding: 14px 0;
    border-top: 1px solid var(--border);
  }
  .what {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 4px;
    min-width: 0;
  }
  .what > .row,
  .what :global(form) {
    margin: 0;
    max-width: 100%;
  }
  strong {
    font-size: 14px;
    font-weight: 600;
  }
  .small {
    margin: 0;
    font-size: 13px;
    line-height: 1.5;
  }
  .note {
    flex: 1 1 260px;
  }
  .link {
    padding: 0;
    border: none;
    background: none;
    color: var(--accent-text);
    font: inherit;
    font-size: 13px;
    text-decoration: underline;
    cursor: pointer;
  }
  code {
    padding: 4px 8px;
    border-radius: 6px;
    background: var(--bg-sunken);
    font-family: var(--font-mono);
    font-size: 12px;
    overflow-wrap: anywhere;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 12px;
    align-items: end;
  }
  .card > ul.parties > li {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    padding: 10px 0;
  }
  dialog {
    width: min(560px, calc(100vw - 24px));
    max-height: calc(100vh - 24px);
    padding: 0;
    border: 1px solid var(--border-input);
    border-radius: 14px;
    background: var(--surface);
    color: var(--text);
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  }
  dialog::backdrop {
    background: rgba(0, 0, 0, 0.5);
  }
  dialog form {
    display: flex;
    flex-direction: column;
    gap: 16px;
    padding: 22px;
  }
  .plan {
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
  .plan .check {
    align-items: flex-start;
  }
  .effect {
    color: var(--warn-text);
  }
  @media (max-width: 640px) {
    .card > ul > li {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
