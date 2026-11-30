<script lang="ts">
  import { t } from '../lib/i18n';
  /**
   * Öffentliche Anmeldeseite /h/<host-id> der Host-Anmeldung durch Tesseract.
   * Caddy leitet hierher um, wenn ein geschützter Host keine gültige Anmeldung sieht. Nach
   * dem Anmelden geht es mit einem Einmal-Code zurück zum Host, der dort sein Cookie setzt.
   * Je nach Host: gemeinsames Passwort und/oder TOTP der Person (Name/E-Mail + Code).
   */
  import Icon from '../lib/components/Icon.svelte';
  import { ApiError, fetchRetry } from '../lib/api';
  import * as webauthn from '../lib/webauthn';

  let { hostId }: { hostId: number } = $props();

  interface LoginInfo {
    domain: string;
    password: boolean;
    factor: 'none' | 'totp' | 'passkey' | 'any';
    totp: boolean;
    passkey: boolean;
    hardware_only: boolean;
    /** Person, die auf diesem Gerät schon angemeldet ist und reicht */
    remembered: string | null;
    /** auf diesem Gerät angemeldete Person (auch ohne Freigabe) */
    person: string | null;
  }

  const query = new URLSearchParams(window.location.search);
  const loginState = query.get('s') ?? '';
  const rd = query.get('rd') ?? '/';
  const name = query.get('n') ?? '';

  let info = $state<LoginInfo | null>(null);
  let password = $state('');
  let username = $state('');
  let code = $state('');
  let remember = $state(false);
  let error = $state('');
  let busy = $state(false);

  async function call<T>(path: string, body?: unknown): Promise<T> {
    const res = await fetchRetry(`/api/hostauth/${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      // Cookie der Person („Gerät merken“) gilt nur auf dieser Seite
      credentials: 'same-origin',
      referrerPolicy: 'no-referrer',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body)
    });
    if (res.status === 204) return undefined as T;
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new ApiError(res.status, typeof data?.detail === 'string' ? data.detail : t('Fehler {0}', res.status));
    return data as T;
  }

  async function load() {
    try {
      info = await call<LoginInfo>(`${hostId}/info`);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  // Name, unter dem der Dienst aufgerufen wurde (bei Wildcards aus der Weiterleitung)
  const shownName = $derived(name || info?.domain || '');
  const needsCode = $derived(!!info && info.totp && !info.remembered);
  const offersPasskey = $derived(!!info && info.passkey && !info.remembered);
  // Nur Passkey: kein Formular-Knopf, angemeldet wird über den Passkey-Knopf
  const passkeyOnly = $derived(offersPasskey && !needsCode);
  const canSubmit = $derived(
    !!info && (!info.password || !!password) && (!needsCode || (!!username.trim() && code.trim().length >= 6))
  );

  async function send(extra: Record<string, unknown>) {
    busy = true;
    error = '';
    try {
      const r = await call<{ redirect: string }>(`${hostId}/login`, {
        password,
        remember,
        state: loginState,
        rd,
        name,
        ...extra
      });
      window.location.assign(r.redirect);
    } catch (err) {
      error =
        err instanceof ApiError && err.status === 401
          ? info?.factor !== 'none'
            ? t('Anmeldung fehlgeschlagen – Angaben prüfen.')
            : t('Passwort falsch.')
          : err instanceof Error
            ? err.message
            : String(err);
      password = '';
      code = '';
      busy = false;
    }
  }

  function submit(e: SubmitEvent) {
    e.preventDefault();
    if (passkeyOnly) return withPasskey();
    return send({ username: needsCode ? username : '', code: needsCode ? code : '' });
  }

  async function withPasskey() {
    if (info?.password && !password) {
      error = t('Erst das Passwort eingeben.');
      return;
    }
    busy = true;
    error = '';
    try {
      const { id, options } = await call<{ id: string; options: Record<string, unknown> }>(`${hostId}/passkey/options`, {});
      const credential = await webauthn.get(options);
      await send({ passkey: { id, credential } });
    } catch (err) {
      error = webauthn.explain(err);
      busy = false;
    }
  }

  async function forget() {
    await call('person/logout', {}).catch(() => undefined);
    await load();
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
    {#if !info && !error}
      <p class="muted">{t('Lade …')}</p>
    {:else if info}
      <span class="eyebrow">{t('Anmeldung')}</span>
      <h1>{shownName}</h1>
      {#if !loginState}
        <p class="info">{t('Bitte die Seite des Dienstes direkt aufrufen – von dort geht es hierher zur Anmeldung.')}</p>
      {:else}
        <form onsubmit={submit}>
          {#if info.remembered}
            <p class="info">{t('Angemeldet als {0} – der Code ist auf diesem Gerät schon bestätigt.', info.remembered)}</p>
          {/if}
          {#if info.password}
            <label class="field">
              {t('Passwort')}
              <!-- svelte-ignore a11y_autofocus -->
              <input class="input" type="password" autocomplete="current-password" required maxlength="256" autofocus bind:value={password} />
            </label>
          {/if}
          {#if needsCode}
            <label class="field">
              {t('Name oder E-Mail')}
              <!-- svelte-ignore a11y_autofocus -->
              <input class="input" autocomplete="username" required maxlength="255" autofocus={!info.password} bind:value={username} />
            </label>
            <label class="field">
              {t('Code aus der Authenticator-App')}
              <input class="input mono" inputmode="numeric" autocomplete="one-time-code" required maxlength="16" bind:value={code} />
            </label>
          {/if}
          {#if needsCode || offersPasskey}
            <label class="check"><input type="checkbox" bind:checked={remember} />{t('Dieses Gerät 30 Tage merken')}</label>
          {/if}
          {#if error}<p class="error" role="alert">{error}</p>{/if}
          {#if !passkeyOnly}
            <button type="submit" class="primary" disabled={busy || !canSubmit}>
              <Icon name="lock" size={16} strokeWidth={2} />
              {busy ? t('Prüfe …') : info.remembered && !info.password ? t('Weiter als {0}', info.remembered) : t('Anmelden')}
            </button>
          {/if}
          {#if offersPasskey}
            {#if !passkeyOnly}<span class="or muted small">{t('oder')}</span>{/if}
            <button
              type="button"
              class={passkeyOnly ? 'primary' : 'secondary'}
              disabled={busy || !webauthn.supported() || (info.password && !password)}
              onclick={withPasskey}
            >
              <Icon name="shield" size={16} strokeWidth={2} />
              {busy && passkeyOnly ? t('Wartet auf das Gerät …') : info.hardware_only ? t('Mit Hardware-Token anmelden') : t('Mit Passkey anmelden')}
            </button>
            {#if !webauthn.supported()}<p class="muted small">{t('Passkeys brauchen HTTPS und einen aktuellen Browser.')}</p>{/if}
          {/if}
        </form>
        {#if info.password}
          <p class="muted small">{t('Das Passwort hast du von der Person bekommen, die den Dienst betreibt.')}</p>
        {/if}
        {#if needsCode}
          <p class="muted small">{t('Handy weg? Statt des Codes geht ein Wiederherstellungscode.')}</p>
        {/if}
        {#if info.person}
          <p class="muted small">
            {t('Auf diesem Gerät angemeldet: {0}.', info.person)}
            <button type="button" class="linkish" onclick={forget}>{t('Nicht du? Abmelden')}</button>
          </p>
        {/if}
      {/if}
    {:else}
      <h1>{t('Fehler')}</h1>
      <p class="error" role="alert">{error}</p>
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
    max-width: 420px;
    gap: 16px;
    padding: 24px;
  }
  form {
    display: flex;
    flex-direction: column;
    gap: 14px;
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
    letter-spacing: -0.02em;
    overflow-wrap: anywhere;
  }
  p {
    margin: 0;
    line-height: 1.55;
  }
  .small {
    font-size: 13px;
  }
  .info {
    padding: 12px 14px;
    border-radius: var(--radius-md);
    background: var(--bg);
    border: 1px solid var(--border);
  }
  button {
    min-height: 48px;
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
  button:disabled {
    opacity: 0.6;
    cursor: default;
  }
  .check {
    display: flex;
    gap: 8px;
    align-items: center;
    font-size: 14px;
  }
  .secondary {
    border: 1px solid var(--border-input);
    background: transparent;
    color: var(--text);
  }
  .or {
    text-align: center;
  }
  .linkish {
    border: none;
    background: none;
    min-height: 0;
    padding: 0;
    color: var(--text-muted);
    text-decoration: underline;
    font-weight: 400;
    font-size: 13px;
  }
  .error {
    padding: 10px 12px;
    border-radius: var(--radius);
    background: var(--bad-soft);
    color: var(--bad-text);
    font-size: 14px;
  }
</style>
