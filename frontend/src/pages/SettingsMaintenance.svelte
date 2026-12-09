<script lang="ts">
  import { t } from '../lib/i18n';
  // Einstellungen › Wartungsseiten: Vorlagen für den Wartungsmodus mit Vorschau
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import SettingsTabs from '../lib/components/SettingsTabs.svelte';
  import Button from '../lib/components/Button.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import MaintenancePageEditor from '../lib/components/MaintenancePageEditor.svelte';
  import { api, type MaintenancePage, type MaintenanceTemplate } from '../lib/api';
  import { defaultPage } from '../lib/maintenance';
  import { toasts } from '../lib/toast.svelte';

  let templates = $state<MaintenanceTemplate[]>([]);
  let error = $state('');
  let busy = $state(false);
  // in Bearbeitung: bestehende Vorlage (id) oder neue (id = null)
  let edit = $state<{ id: number | null; name: string; page: MaintenancePage } | null>(null);
  let confirmDelete = $state(false);

  async function load(select?: number) {
    try {
      templates = await api.get<MaintenanceTemplate[]>('/maintenance/templates');
      error = '';
      const pick = templates.find((x) => x.id === (select ?? edit?.id)) ?? templates[0];
      if (pick && (select !== undefined || !edit)) open(pick);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  load();

  function open(tpl: MaintenanceTemplate) {
    edit = { id: tpl.id, name: tpl.name, page: $state.snapshot(tpl.page) };
    confirmDelete = false;
  }

  function create(from?: MaintenanceTemplate) {
    edit = {
      id: null,
      name: from ? t('{0} (Kopie)', from.name) : t('Neue Vorlage'),
      page: from ? $state.snapshot(from.page) : defaultPage()
    };
    confirmDelete = false;
  }

  async function save() {
    if (!edit) return;
    busy = true;
    try {
      const body = { name: edit.name, page: edit.page };
      const r = edit.id
        ? await api.put<MaintenanceTemplate>(`/maintenance/templates/${edit.id}`, body)
        : await api.post<MaintenanceTemplate>('/maintenance/templates', body);
      toasts.show('ok', t('Vorlage „{0}“ gespeichert.', r.name));
      await load(r.id);
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e), 10000);
    } finally {
      busy = false;
    }
  }

  async function remove() {
    if (!edit?.id) return;
    busy = true;
    try {
      await api.del(`/maintenance/templates/${edit.id}`);
      toasts.show('info', t('Vorlage „{0}“ gelöscht.', edit.name));
      edit = null;
      await load();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e), 10000);
    } finally {
      busy = false;
      confirmDelete = false;
    }
  }

  const current = $derived(templates.find((x) => x.id === edit?.id) ?? null);
</script>

<AppShell active="settings">
  <PageHeader
    title={t('Einstellungen')}
    subtitle={t('Vorlagen für die Wartungsseite. Pro Host lässt sich beim Starten der Wartung eine Vorlage wählen oder eine eigene Seite anlegen.')}
  />
  <SettingsTabs current="#/settings-maintenance" />

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}

  <div class="layout">
    <nav class="card list" aria-label={t('Vorlagen')}>
      <h2>{t('Vorlagen')}</h2>
      <ul>
        {#each templates as tpl (tpl.id)}
          <li>
            <button type="button" class:on={edit?.id === tpl.id} aria-current={edit?.id === tpl.id ? 'true' : undefined} onclick={() => open(tpl)}>
              <span>{tpl.name}</span>
              {#if tpl.used.length}<span class="muted small">{t('in Nutzung: {0}', tpl.used.length)}</span>{/if}
            </button>
          </li>
        {:else}
          <li class="muted small">{t('Noch keine Vorlagen.')}</li>
        {/each}
      </ul>
      <Button variant="secondary" size="sm" icon="plus" label={t('Neue Vorlage')} onClick={() => create()} />
    </nav>

    {#if edit}
      <section class="card main" aria-labelledby="tpl-title">
        <div class="row">
          <h2 id="tpl-title">{edit.id ? t('Vorlage bearbeiten') : t('Neue Vorlage')}</h2>
          <span class="spacer"></span>
          {#if current}
            <Button variant="ghost" size="sm" label={t('Duplizieren')} onClick={() => create(current!)} />
          {/if}
        </div>
        <label class="field name">{t('Name')}<input class="input" bind:value={edit.name} maxlength="64" required /></label>
        <MaintenancePageEditor bind:page={edit.page} />
        {#if current?.used.length}
          <p class="muted small">{t('Gerade in Wartung mit dieser Vorlage: {0}. Änderungen gelten dort sofort.', current.used.join(', '))}</p>
        {/if}
        <div class="row">
          <Button label={busy ? t('Speichert …') : t('Speichern')} icon="check" disabled={busy || !edit.name.trim()} onClick={save} />
          {#if edit.id}
            {#if confirmDelete}
              <span class="small">{t('Wirklich löschen?')}</span>
              <Button variant="danger" size="sm" label={t('Ja, löschen')} disabled={busy} onClick={remove} />
              <Button variant="ghost" size="sm" label={t('Abbrechen')} onClick={() => (confirmDelete = false)} />
            {:else}
              <Button
                variant="ghost"
                icon="trash"
                label={t('Löschen')}
                disabled={busy || !!current?.used.length}
                onClick={() => (confirmDelete = true)}
              />
            {/if}
          {/if}
        </div>
      </section>
    {/if}
  </div>
</AppShell>

<style>
  .layout {
    display: grid;
    grid-template-columns: 240px minmax(0, 1fr);
    gap: 16px;
    align-items: start;
  }
  @media (max-width: 900px) {
    .layout {
      grid-template-columns: minmax(0, 1fr);
    }
  }
  .list ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .list button {
    width: 100%;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 2px;
    padding: 10px 12px;
    border-radius: var(--radius);
    border: 1px solid transparent;
    background: none;
    color: var(--text);
    font: inherit;
    font-size: 14px;
    text-align: left;
    cursor: pointer;
  }
  .list button:hover {
    background: var(--bg);
  }
  .list button.on {
    border-color: var(--accent);
    background: var(--bg);
  }
  h2 {
    margin: 0;
    font-size: 15px;
  }
  .name {
    max-width: 360px;
  }
  .small {
    font-size: 12px;
  }
  p {
    margin: 0;
  }
</style>
