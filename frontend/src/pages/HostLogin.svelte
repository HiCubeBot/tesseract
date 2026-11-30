<script lang="ts">
  import { t } from '../lib/i18n';
  /**
   * Öffentliche Anmeldeseite /h/<host-id> der Host-Anmeldung durch Tesseract.
   * Caddy leitet hierher um, wenn ein geschützter Host keine gültige Anmeldung sieht. Nach
   * dem Anmelden geht es mit einem Einmal-Code zurück zum Host, der dort sein Cookie setzt.
   */
  import Icon from '../lib/components/Icon.svelte';
  import { ApiError, fetchRetry } from '../lib/api';

  let { hostId }: { hostId: number } = $props();

  interface LoginInfo {
    domain: string;
    methods: string[];
  }

  const query = new URLSearchParams(window.location.search);
  const loginState = query.get('s') ?? '';
  const rd = query.get('rd') ?? '/';
  const name = query.get('n') ?? '';

  let info = $state<LoginInfo | null>(null);
  let password = $state('');
  let error = $state('');
  let busy = $state(false);

  async function call<T>(path: string, body?: unknown): Promise<T> {
    const res = await fetchRetry(`/api/hostauth/${hostId}/${path}`, {
      method: body === undefined ? 'GET' : 'POST',
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body)
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new ApiError(res.status, typeof data?.detail === 'string' ? data.detail : t('Fehler {0}', res.status));
    return data as T;
  }

  async function load() {
    try {
      info = await call<LoginInfo>('info');
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  // Name, unter dem der Dienst aufgerufen wurde (bei Wildcards aus der Weiterleitung)
  const shownName = $derived(name || info?.domain || '');

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    error = '';
    try {
      const r = await call<{ redirect: string }>('login', { password, state: loginState, rd, name });
      window.location.assign(r.redirect);
    } catch (err) {
      error =
        err instanceof ApiError && err.status === 401
          ? t('Passwort falsch.')
          : err instanceof Error
            ? err.message
            : String(err);
      password = '';
      busy = false;
    }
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
      {:else if info.methods.includes('password')}
        <form onsubmit={submit}>
          <label class="field">
            {t('Passwort')}
            <!-- svelte-ignore a11y_autofocus -->
            <input class="input" type="password" autocomplete="current-password" required maxlength="256" autofocus bind:value={password} />
          </label>
          {#if error}<p class="error" role="alert">{error}</p>{/if}
          <button type="submit" class="primary" disabled={busy || !password}>
            <Icon name="lock" size={16} strokeWidth={2} /> {busy ? t('Prüfe …') : t('Anmelden')}
          </button>
        </form>
        <p class="muted small">{t('Das Passwort hast du von der Person bekommen, die den Dienst betreibt.')}</p>
      {:else}
        <p class="info">{t('Für diesen Dienst ist noch keine Anmeldung eingerichtet.')}</p>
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
  .error {
    padding: 10px 12px;
    border-radius: var(--radius);
    background: var(--bad-soft);
    color: var(--bad-text);
    font-size: 14px;
  }
</style>
