<script lang="ts">
  import { t } from '../lib/i18n';
  /**
   * Öffentliche Seite /a/<token>: Eine Person richtet ihre Faktoren für die Host-Anmeldung
   * selbst ein (TOTP). Den Link erzeugt ein Admin unter Nutzer › Person.
   */
  import Icon from '../lib/components/Icon.svelte';
  import { ApiError, fetchRetry, formatDate, type PersonPasskey } from '../lib/api';
  import * as webauthn from '../lib/webauthn';

  let { token }: { token: string } = $props();

  interface Account {
    person: string;
    passkeys: PersonPasskey[];
    totp: boolean;
    totp_since: string | null;
    recovery_left: number;
    expires_at: string;
  }
  interface TotpStart {
    secret: string;
    uri: string;
    qr_svg: string;
  }

  let account = $state<Account | null>(null);
  let setup = $state<TotpStart | null>(null);
  let recovery = $state<string[] | null>(null);
  let code = $state('');
  let keyName = $state('');
  let error = $state('');
  let busy = $state(false);

  async function call<T>(path: string, body?: unknown): Promise<T> {
    const res = await fetchRetry(`/api/account/${encodeURIComponent(token)}${path}`, {
      method: body === undefined ? 'GET' : body === null ? 'DELETE' : 'POST',
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
      headers: body === undefined || body === null ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined || body === null ? undefined : JSON.stringify(body)
    });
    if (res.status === 204) return undefined as T;
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new ApiError(res.status, typeof data?.detail === 'string' ? data.detail : t('Fehler {0}', res.status));
    return data as T;
  }

  async function load() {
    try {
      account = await call<Account>('');
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  async function run(fn: () => Promise<void>) {
    busy = true;
    error = '';
    try {
      await fn();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }

  const addPasskey = (hardware: boolean) =>
    run(async () => {
      try {
        const { id, options } = await call<{ id: string; options: Record<string, unknown> }>('/passkeys/options', { hardware });
        const credential = await webauthn.create(options);
        await call('/passkeys', { id, credential, name: keyName || (hardware ? t('Sicherheitsschlüssel') : t('Passkey')) });
      } catch (e) {
        throw new Error(webauthn.explain(e));
      }
      keyName = '';
      await load();
    });

  const removePasskey = (k: PersonPasskey) =>
    run(async () => {
      if (!window.confirm(t('Passkey „{0}“ entfernen?', k.name))) return;
      await call(`/passkeys/${k.id}`, null);
      await load();
    });

  const start = () =>
    run(async () => {
      setup = await call<TotpStart>('/totp/start', {});
      recovery = null;
      code = '';
    });

  const confirm = (e: SubmitEvent) => {
    e.preventDefault();
    return run(async () => {
      recovery = (await call<{ recovery_codes: string[] }>('/totp/confirm', { code })).recovery_codes;
      setup = null;
      code = '';
      await load();
    });
  };

  const renewRecovery = (e: SubmitEvent) => {
    e.preventDefault();
    return run(async () => {
      recovery = (await call<{ recovery_codes: string[] }>('/recovery', { code })).recovery_codes;
      code = '';
      await load();
    });
  };

  function downloadCodes() {
    if (!recovery || !account) return;
    const lines = [t('Tesseract – {0}', account.person), t('Wiederherstellungscodes (je einmal gültig)'), '', ...recovery, ''];
    const text = lines.join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
    a.download = 'tesseract-wiederherstellungscodes.txt';
    a.click();
    URL.revokeObjectURL(a.href);
  }
</script>

<div class="page">
  <header class="brand">
    <div class="logo">
      <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" style="stroke: var(--bg)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3h18v18H3z"></path><path d="M8 8h8v8H8z"></path><path d="M3 3l5 5M21 3l-5 5M3 21l5-5M21 21l-5-5"></path></svg>
    </div>
    <span class="brand-name">{t('Tesseract')}</span>
  </header>

  <main class="card">
    {#if !account && !error}
      <p class="muted">{t('Lade …')}</p>
    {:else if account}
      <span class="eyebrow">{t('Anmeldung einrichten')}</span>
      <h1>{account.person}</h1>
      <p class="muted small">{t('Dieser Link gilt bis {0}.', formatDate(account.expires_at))}</p>

      {#if recovery}
        <section class="box ok" aria-labelledby="rec-title">
          <h2 id="rec-title">{t('Wiederherstellungscodes')}</h2>
          <p class="small">{t('Gut aufheben (z. B. im Passwort-Manager). Jeder Code gilt genau einmal – falls das Handy weg ist. Sie werden nur jetzt angezeigt.')}</p>
          <ul class="codes mono">{#each recovery as c (c)}<li>{c}</li>{/each}</ul>
          <button type="button" class="secondary" onclick={downloadCodes}><Icon name="download" size={16} strokeWidth={2} /> {t('Als Datei speichern')}</button>
        </section>
      {/if}

      <section class="box" aria-labelledby="pk-title">
        <h2 id="pk-title">{t('Passkeys und Hardware-Token')}</h2>
        <p class="small">
          {t('Anmelden mit Fingerabdruck, Gesicht, PIN des Geräts oder einem Sicherheitsschlüssel (YubiKey, Nitrokey, SoloKey). Am besten zwei eintragen – z. B. Haupt- und Ersatz-Token.')}
        </p>
        {#if account.passkeys.length}
          <ul class="keys">
            {#each account.passkeys as k (k.id)}
              <li>
                <span class="stack">
                  <strong>{k.name}</strong>
                  <span class="muted small">
                    {k.device_type === 'single_device' ? t('Hardware-Token / gerätegebunden') : t('synchronisierter Passkey')} ·
                    {t('angelegt {0}', formatDate(k.created_at))}{k.last_used_at ? ` · ${t('zuletzt {0}', formatDate(k.last_used_at))}` : ''}
                  </span>
                </span>
                <button type="button" class="ghost" disabled={busy} onclick={() => removePasskey(k)}>{t('Entfernen')}</button>
              </li>
            {/each}
          </ul>
        {/if}
        {#if webauthn.supported()}
          <label class="field">
            {t('Name (z. B. „YubiKey blau“)')}
            <input class="input" maxlength="64" bind:value={keyName} />
          </label>
          <div class="pair">
            <button type="button" class="secondary" disabled={busy} onclick={() => addPasskey(true)}>{t('Sicherheitsschlüssel hinzufügen')}</button>
            <button type="button" class="secondary" disabled={busy} onclick={() => addPasskey(false)}>{t('Passkey dieses Geräts')}</button>
          </div>
        {:else}
          <p class="muted small">{t('Passkeys brauchen HTTPS und einen aktuellen Browser.')}</p>
        {/if}
      </section>

      <section class="box" aria-labelledby="totp-title">
        <h2 id="totp-title">{t('Authenticator-App (TOTP)')}</h2>
        {#if setup}
          <p class="small">{t('QR-Code mit der App scannen (z. B. Aegis, 2FAS, Google Authenticator) und den angezeigten 6-stelligen Code eingeben.')}</p>
          <!-- eslint-disable-next-line svelte/no-at-html-tags -- SVG vom eigenen Server (segno) -->
          <div class="qr" aria-label={t('QR-Code für die Authenticator-App')}>{@html setup.qr_svg}</div>
          <details>
            <summary class="small">{t('Kein Scan möglich? Schlüssel von Hand eingeben')}</summary>
            <code class="mono secret">{setup.secret}</code>
          </details>
          <form onsubmit={confirm}>
            <label class="field">
              {t('Code aus der App')}
              <input class="input mono" inputmode="numeric" autocomplete="one-time-code" maxlength="8" required bind:value={code} />
            </label>
            <button type="submit" class="primary" disabled={busy || code.length < 6}>{busy ? t('Prüfe …') : t('Bestätigen')}</button>
          </form>
        {:else if account.totp}
          <p class="small">
            {t('Eingerichtet am {0}. Noch {1} Wiederherstellungscodes.', formatDate(account.totp_since), account.recovery_left)}
          </p>
          <form onsubmit={renewRecovery}>
            <label class="field">
              {t('Neue Wiederherstellungscodes – aktueller Code aus der App')}
              <input class="input mono" inputmode="numeric" autocomplete="one-time-code" maxlength="8" required bind:value={code} />
            </label>
            <button type="submit" class="secondary" disabled={busy || code.length < 6}>{t('Neue Codes erzeugen')}</button>
          </form>
          <button type="button" class="secondary" disabled={busy} onclick={start}>{t('Neues Handy einrichten')}</button>
        {:else}
          <p class="small">{t('Für Dienste mit Host-Anmeldung per TOTP. Du brauchst eine Authenticator-App auf dem Handy.')}</p>
          <button type="button" class="primary" disabled={busy} onclick={start}>{t('TOTP einrichten')}</button>
        {/if}
      </section>
      {#if error}<p class="error" role="alert">{error}</p>{/if}
    {:else}
      <h1>{t('Link ungültig')}</h1>
      <p class="error" role="alert">{error}</p>
      <p class="muted small">{t('Der Link ist abgelaufen oder wurde ersetzt. Bitte bei der Person melden, die dir den Link geschickt hat.')}</p>
    {/if}
  </main>
</div>

<style>
  .page {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 20px;
    padding: 32px 16px;
    font-size: 15px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .logo {
    width: 34px;
    height: 34px;
    border-radius: 9px;
    background: var(--text);
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .brand-name {
    font-weight: 700;
    font-size: 17px;
  }
  main {
    width: 100%;
    max-width: 480px;
    gap: 16px;
    padding: 24px;
  }
  .eyebrow {
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--text-muted);
  }
  h1 {
    margin: 0;
    font-size: 24px;
    line-height: 1.2;
    overflow-wrap: anywhere;
  }
  h2 {
    margin: 0;
    font-size: 16px;
  }
  p {
    margin: 0;
    line-height: 1.55;
  }
  .small {
    font-size: 13px;
  }
  .box {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 16px;
    border-radius: var(--radius-md);
    border: 1px solid var(--border);
    background: var(--bg);
  }
  .box.ok {
    border-color: var(--accent);
  }
  form {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .qr {
    width: 200px;
    height: 200px;
    align-self: center;
  }
  .qr :global(svg) {
    width: 100%;
    height: 100%;
  }
  .secret {
    display: block;
    margin-top: 6px;
    overflow-wrap: anywhere;
    font-size: 14px;
  }
  .codes {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 16px;
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: 15px;
  }
  button {
    min-height: 46px;
    border-radius: var(--radius-md);
    font: inherit;
    font-weight: 600;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
  .primary {
    border: none;
    background: var(--text);
    color: var(--bg);
  }
  .secondary {
    border: 1px solid var(--border-input);
    background: transparent;
    color: var(--text);
  }
  button:disabled {
    opacity: 0.6;
    cursor: default;
  }
  .keys {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .keys li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }
  .stack {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  .pair {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 8px;
  }
  .ghost {
    min-height: 36px;
    border: none;
    background: transparent;
    color: var(--text-muted);
    text-decoration: underline;
    font-weight: 400;
  }
  .error {
    padding: 10px 12px;
    border-radius: var(--radius);
    background: var(--bad-soft);
    color: var(--bad-text);
    font-size: 14px;
  }
</style>
