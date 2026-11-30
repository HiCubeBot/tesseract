<script lang="ts">
  import { t } from '../i18n';
  /**
   * Nutzer › Person: Faktoren für die Host-Anmeldung (TOTP). Der Admin erzeugt einen
   * Einrichtungslink, die Person richtet ihre Faktoren damit selbst ein.
   */
  import Button from './Button.svelte';
  import StatusPill from './StatusPill.svelte';
  import ConfirmDialog from './ConfirmDialog.svelte';
  import { api, formatDate, type Person } from '../api';
  import { toasts } from '../toast.svelte';

  interface Props {
    person: Person;
    onChange: () => void;
  }

  let { person, onChange }: Props = $props();

  interface SetupLink {
    url: string;
    expires_at: string;
    qr_svg: string;
  }

  let link = $state<SetupLink | null>(null);
  let busy = $state(false);
  let copied = $state(false);
  let confirmReset = $state(false);

  async function createLink() {
    busy = true;
    try {
      link = await api.post<SetupLink>(`/persons/${person.id}/setup-link`, {});
      onChange();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      busy = false;
    }
  }

  async function revokeLink() {
    busy = true;
    try {
      await api.del(`/persons/${person.id}/setup-link`);
      link = null;
      toasts.show('ok', t('Einrichtungslink widerrufen.'));
      onChange();
    } finally {
      busy = false;
    }
  }

  let removeKey = $state<Person['passkeys'][number] | null>(null);

  async function deletePasskey() {
    const k = removeKey;
    removeKey = null;
    if (!k) return;
    busy = true;
    try {
      await api.del(`/persons/${person.id}/passkeys/${k.id}`);
      toasts.show('ok', t('Passkey „{0}“ entfernt.', k.name));
      onChange();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      busy = false;
    }
  }

  async function resetTotp() {
    confirmReset = false;
    busy = true;
    try {
      await api.del(`/persons/${person.id}/totp`);
      toasts.show('ok', t('TOTP von {0} entfernt.', person.name));
      onChange();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    } finally {
      busy = false;
    }
  }

  async function copy() {
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link.url);
      copied = true;
      setTimeout(() => (copied = false), 2000);
    } catch {
      /* Link steht ja da */
    }
  }
</script>

<section class="factors" aria-labelledby="factors-title">
  <div class="row">
    <h3 id="factors-title">{t('Anmeldung an Hosts')}</h3>
    <span class="spacer"></span>
    <Button
      size="sm"
      variant="secondary"
      icon="send"
      label={busy ? t('Erstellt …') : t('Einrichtungslink')}
      disabled={busy || person.disabled}
      onClick={createLink}
    />
  </div>
  <p class="muted small">
    {t('Für Hosts mit Host-Anmeldung per TOTP oder Passkey. Die Person richtet ihre Authenticator-App und Passkeys/Hardware-Token über den Link selbst ein (7 Tage gültig) – du siehst kein Geheimnis.')}
  </p>

  <ul class="list">
    {#each person.passkeys as k (k.id)}
      <li>
        <span class="stack">
          <strong>{k.name}</strong>
          <span class="muted small">
            {k.device_type === 'single_device' ? t('Hardware-Token / gerätegebunden') : t('synchronisierter Passkey')} ·
            {t('angelegt {0}', formatDate(k.created_at))}
          </span>
        </span>
        <span class="spacer"></span>
        <Button variant="ghost" size="sm" label={t('Entfernen')} disabled={busy} onClick={() => (removeKey = k)} />
      </li>
    {/each}
    <li>
      <span class="stack">
        <strong>{t('TOTP (Authenticator-App)')}</strong>
        <span class="muted small">
          {#if person.totp}
            {t('eingerichtet am {0} · {1} Wiederherstellungscodes übrig', formatDate(person.totp_since), person.recovery_left)}
          {:else}
            {t('nicht eingerichtet')}
          {/if}
        </span>
      </span>
      <span class="spacer"></span>
      {#if person.totp}
        <StatusPill tone="ok" label={t('aktiv')} />
        <Button variant="ghost" size="sm" label={t('Zurücksetzen')} disabled={busy} onClick={() => (confirmReset = true)} />
      {:else}
        <StatusPill tone="neutral" label={t('aus')} />
      {/if}
    </li>
  </ul>

  {#if link}
    <div class="share">
      <!-- eslint-disable-next-line svelte/no-at-html-tags -- SVG vom eigenen Server (segno) -->
      <div class="qr" aria-label={t('QR-Code für den Einrichtungslink')}>{@html link.qr_svg}</div>
      <div class="stack">
        <label class="field">
          {t('Link – nur an {0} weitergeben', person.name)}
          <span class="link-row">
            <input class="input mono" readonly value={link.url} onfocus={(e) => e.currentTarget.select()} />
            <Button variant="secondary" size="sm" label={copied ? t('Kopiert') : t('Kopieren')} onClick={copy} />
          </span>
        </label>
        <p class="muted small">{t('Gültig bis {0}. Ein neuer Link macht den alten ungültig.', formatDate(link.expires_at))}</p>
      </div>
    </div>
  {:else if person.setup_link_expires_at}
    <p class="muted small">
      {t('Offener Einrichtungslink bis {0}.', formatDate(person.setup_link_expires_at))}
      <button type="button" class="linkish" disabled={busy} onclick={revokeLink}>{t('Widerrufen')}</button>
    </p>
  {/if}

  {#if removeKey}
    <ConfirmDialog
      title={t('Passkey „{0}“ entfernen?', removeKey.name)}
      text={t('Mit diesem Schlüssel kann sich {0} danach nicht mehr anmelden. Laufende Anmeldungen mit Passkey enden.', person.name)}
      confirmLabel={t('Entfernen')}
      onConfirm={deletePasskey}
      onCancel={() => (removeKey = null)}
    />
  {/if}

  {#if confirmReset}
    <ConfirmDialog
      title={t('TOTP zurücksetzen?')}
      text={t('{0} kann sich an Hosts mit TOTP erst wieder anmelden, wenn TOTP neu eingerichtet ist. Laufende Anmeldungen mit TOTP enden.', person.name)}
      confirmLabel={t('Zurücksetzen')}
      onConfirm={resetTotp}
      onCancel={() => (confirmReset = false)}
    />
  {/if}
</section>

<style>
  .factors {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-top: 16px;
    border-top: 1px solid var(--border);
  }
  h3 {
    margin: 0;
    font-size: 14px;
  }
  .list {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .list li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding: 8px 0;
  }
  .stack {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }
  .share {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: flex-start;
  }
  .qr {
    width: 160px;
    height: 160px;
    flex: none;
  }
  .qr :global(svg) {
    width: 100%;
    height: 100%;
  }
  .link-row {
    display: flex;
    gap: 8px;
  }
  .link-row .input {
    flex: 1;
    min-width: 0;
  }
  .linkish {
    border: none;
    background: none;
    padding: 0;
    color: var(--accent-text, var(--accent));
    text-decoration: underline;
    cursor: pointer;
    font: inherit;
  }
</style>
