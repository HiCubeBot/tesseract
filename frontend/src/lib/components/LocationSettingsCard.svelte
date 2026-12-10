<script lang="ts">
  import { t } from '../i18n';
  // Einstellungen › Allgemein: Standorte erfassen und Reaktion je Regel (#52)
  import Button from './Button.svelte';
  import Toggle from './Toggle.svelte';
  import ConfirmDialog from './ConfirmDialog.svelte';
  import {
    api,
    LOCATION_ACTIONS,
    LOCATION_RULES,
    type LocationAction,
    type LocationRule,
    type LocationSettings
  } from '../api';
  import { toasts } from '../toast.svelte';

  let s = $state<LocationSettings | null>(null);
  let saving = $state(false);
  let confirmOff = $state(false);

  async function load() {
    try {
      s = await api.get<LocationSettings>('/locations/settings');
    } catch {
      s = null;
    }
  }
  load();

  async function save(e?: SubmitEvent) {
    e?.preventDefault();
    if (!s) return;
    saving = true;
    try {
      s = await api.put<LocationSettings>('/locations/settings', s);
      toasts.show('ok', t('Gespeichert.'));
    } catch (err) {
      toasts.show('bad', err instanceof Error ? err.message : String(err));
    } finally {
      saving = false;
    }
  }

  function setEnabled(v: boolean) {
    if (!s) return;
    if (!v) {
      // Abschalten löscht alle Standorte – erst nachfragen
      s.enabled = true;
      confirmOff = true;
      return;
    }
    s.enabled = true;
    save();
  }

  async function turnOff() {
    if (!s) return;
    confirmOff = false;
    s.enabled = false;
    await save();
  }

  const rules = Object.keys(LOCATION_RULES) as LocationRule[];
  const actions = Object.keys(LOCATION_ACTIONS) as LocationAction[];
</script>

<form class="card" aria-labelledby="loc-title" onsubmit={save}>
  <h2 id="loc-title">{t('Standorte')}</h2>
  {#if s}
    <Toggle
      label={t('Standorte erfassen und prüfen')}
      description={t('Merkt sich je Gerät, IP-Adresse und Stunde den Ort (GeoIP) und warnt bei auffälligen Ortswechseln. Aufbewahrung wie die Logs.')}
      checked={s.enabled}
      onChange={setEnabled}
    />
    {#if confirmOff}
      <ConfirmDialog
        title={t('Standorte abschalten?')}
        text={t('Alle gespeicherten Standorte, Warnungen und Ausnahmen werden sofort gelöscht.')}
        confirmLabel={t('Abschalten und löschen')}
        onConfirm={turnOff}
        onCancel={() => (confirmOff = false)}
      />
    {/if}
    {#if s.enabled}
      <div class="rules">
        {#each rules as r (r)}
          <label class="rule">
            <span class="stack">
              <span class="name">{LOCATION_RULES[r].label}</span>
              <span class="muted small">{LOCATION_RULES[r].hint}</span>
            </span>
            <select class="input" bind:value={s.rules[r]} aria-label={t('Reaktion: {0}', LOCATION_RULES[r].label)}>
              {#each actions as a (a)}
                <option value={a}>{LOCATION_ACTIONS[a]}</option>
              {/each}
            </select>
          </label>
        {/each}
      </div>
      <div class="grid2">
        <label class="field">
          {t('Höchstgeschwindigkeit (km/h)')}
          <input class="input" type="number" min="100" max="5000" bind:value={s.speed_kmh} />
          <span class="muted small">{t('Mobilfunk und VPN: doppelt so viel.')}</span>
        </label>
        <label class="field">
          {t('„Bekannt“ gilt (Tage)')}
          <input class="input" type="number" min="1" max="365" bind:value={s.known_days} />
        </label>
      </div>
      <p class="muted small">
        {t('„Gerät vorläufig sperren“: Das Zertifikat bleibt gültig, Caddy lässt das Gerät aber nicht mehr durch, bis du es unter Nutzer freigibst. Bei Personen ohne Zertifikat (Host-Anmeldung) endet stattdessen die Anmeldung. „Benachrichtigen“ nutzt das Ereignis „Auffälliger Standortwechsel“ unter Benachrichtigungen. Bekannte Netze (Integrationen › Netze) zählen nie als auffällig.')}
      </p>
      <div class="row"><Button type="submit" label={saving ? t('Speichert …') : t('Speichern')} disabled={saving} /></div>
    {/if}
  {/if}
</form>

<style>
  .rules {
    display: flex;
    flex-direction: column;
  }
  .rule {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 14px;
    padding: 10px 0;
    border-top: 1px solid var(--border);
  }
  .stack {
    flex: 1 1 220px;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .name {
    font-weight: 500;
  }
  .rule select {
    flex: 0 1 220px;
  }
  .grid2 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 12px;
  }
  .field {
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 13px;
    font-weight: 500;
  }
  .muted {
    color: var(--text-muted);
  }
  .small {
    font-size: 13px;
    font-weight: 400;
  }
  .row {
    display: flex;
    gap: 10px;
  }
</style>
