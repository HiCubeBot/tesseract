<script lang="ts">
  // Nutzer › Person: Auskunft als Datei und Löschen samt Audit-Log (#72)
  import { t } from '../i18n';
  import { api, type Person } from '../api';
  import { fmt } from '../stats';
  import { toasts } from '../toast.svelte';
  import Alert from './Alert.svelte';
  import Button from './Button.svelte';
  import ConfirmDialog from './ConfirmDialog.svelte';

  interface Preview {
    devices: number;
    requests: number;
    audit: number;
    hints: string[];
  }

  let { person, onErased }: { person: Person; onErased?: () => void } = $props();

  const HINTS: Record<string, string> = {
    external: t('Im externen Log-Speicher bleiben Einträge mit dem Namen bis zu dessen Frist.'),
    backup: t('Backups enthalten die Daten, bis sie gelöscht sind.'),
    git: t('Der Git-Verlauf enthält den Namen in früheren Ständen.'),
    ldap: t('Die Person kommt aus LDAP. Entferne sie auch dort, sonst legt der nächste Abgleich sie wieder an.')
  };

  let preview = $state<Preview | null>(null);
  let busy = $state(false);

  async function ask() {
    try {
      preview = await api.get<Preview>(`/privacy/persons/${person.id}/erase`);
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e), 10000);
    }
  }

  async function erase() {
    if (busy) return;
    busy = true;
    try {
      const r = await api.post<{ alias: string }>(`/privacy/persons/${person.id}/erase`);
      preview = null;
      toasts.show('ok', t('Gelöscht. Im Audit-Log steht jetzt {0}.', r.alias), 10000);
      onErased?.();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e), 10000);
    } finally {
      busy = false;
    }
  }
</script>

<section class="data" aria-labelledby="data-title">
  <h3 id="data-title">{t('Datenschutz')}</h3>
  <p class="muted small">{t('Auskunft: alles, was zu dieser Person gespeichert ist, ohne Schlüssel und Passwörter.')}</p>
  <div class="row">
    <Button variant="secondary" size="sm" icon="download" label={t('Auskunft (JSON)')} href={`/api/privacy/persons/${person.id}/export.json`} />
    <Button variant="secondary" size="sm" icon="download" label={t('Auskunft (CSV)')} href={`/api/privacy/persons/${person.id}/export.csv`} />
    <span class="spacer"></span>
    <Button variant="danger" size="sm" icon="trash" label={t('Mit allen Spuren löschen')} onClick={ask} />
  </div>
  {#if preview}
    {#if preview.hints.length}
      <Alert tone="warn" title={t('Hier kann Tesseract nichts löschen')} text={preview.hints.map((h) => HINTS[h] ?? h).join(' ')} />
    {/if}
    <ConfirmDialog
      title={t('Person mit allen Spuren löschen?')}
      text={t('Entfernt werden {0} Geräte und {1} Log-Einträge. In {2} Einträgen des Audit-Logs ersetzt ein Pseudonym den Namen. Das lässt sich nicht rückgängig machen.', preview.devices, fmt(preview.requests), fmt(preview.audit))}
      word={person.name}
      confirmLabel={busy ? t('Löscht …') : t('Endgültig löschen')}
      onConfirm={erase}
      onCancel={() => (preview = null)}
    />
  {/if}
</section>

<style>
  .data {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  h3 {
    margin: 0;
    font-size: 15px;
  }
  .small {
    margin: 0;
    font-size: 13px;
  }
</style>
