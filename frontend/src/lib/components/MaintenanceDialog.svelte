<script lang="ts">
  import { t } from '../i18n';
  // Wartung für einen oder mehrere Hosts einrichten: sofort oder geplant, ganzer Host oder
  // Pfade, Ausnahmen (Netze, Geräte, Pfade), Vorlage oder eigene Seite.
  import { onMount } from 'svelte';
  import SegmentedControl from './SegmentedControl.svelte';
  import ChipInput from './ChipInput.svelte';
  import Button from './Button.svelte';
  import MaintenancePageEditor from './MaintenancePageEditor.svelte';
  import {
    api,
    type Host,
    type IpList,
    type MaintenanceApplied,
    type MaintenancePage,
    type MaintenancePlan,
    type MaintenanceTemplate
  } from '../api';
  import { defaultPage, fromLocalInput, toLocalInput } from '../maintenance';
  import { toasts } from '../toast.svelte';

  interface Props {
    hosts: Host[];
    onDone?: (r: MaintenanceApplied) => void;
    onClose?: () => void;
  }

  let { hosts, onDone, onClose }: Props = $props();
  const id = $props.id();
  let dialog: HTMLDialogElement;

  const single = $derived(hosts.length === 1 ? hosts[0] : null);

  let templates = $state<MaintenanceTemplate[]>([]);
  let lists = $state<IpList[]>([]);
  let loaded = $state(false);
  let busy = $state(false);
  let error = $state('');

  // Formular
  let when = $state(0); // 0 = sofort, 1 = geplant
  let startLocal = $state('');
  let endLocal = $state('');
  let scope = $state(0); // 0 = ganzer Host, 1 = nur Pfade
  let paths = $state<string[]>([]);
  let reason = $state('');
  let contact = $state('');
  let exemptPaths = $state<string[]>([]);
  let exemptLists = $state<number[]>([]);
  let exemptInternal = $state(false);
  let exemptHostDevices = $state(false);
  let exemptAdminDevices = $state(true);
  let pageKind = $state(0); // 0 = Vorlage, 1 = eigene Seite
  let templateId = $state<number | null>(null);
  let page = $state<MaintenancePage>(defaultPage());

  onMount(async () => {
    dialog.showModal();
    try {
      const existing = single?.maintenance ? api.get<{ maintenance: MaintenancePlan | null }>(`/hosts/${single.id}/maintenance`) : null;
      [templates, lists] = await Promise.all([
        api.get<MaintenanceTemplate[]>('/maintenance/templates'),
        api.get<IpList[]>('/ip-lists')
      ]);
      templateId = templates[0]?.id ?? null;
      const m = existing ? (await existing).maintenance : null;
      if (m) fill(m);
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      loaded = true;
    }
  });

  function fill(m: MaintenancePlan) {
    when = m.start ? 1 : 0;
    startLocal = toLocalInput(m.start);
    endLocal = toLocalInput(m.end);
    scope = m.paths.length ? 1 : 0;
    paths = [...m.paths];
    reason = m.reason;
    contact = m.contact;
    exemptPaths = [...m.exempt_paths];
    exemptLists = [...m.exempt_list_ids];
    exemptInternal = m.exempt_internal;
    exemptHostDevices = m.exempt_host_devices;
    exemptAdminDevices = m.exempt_admin_devices;
    if (m.page) {
      pageKind = 1;
      page = { ...defaultPage(), ...m.page };
    } else if (m.template_id) {
      templateId = m.template_id;
    }
  }

  /** Ende in x Minuten ab Beginn (oder jetzt) */
  function endIn(minutes: number) {
    const base = when === 1 && startLocal ? new Date(startLocal).getTime() : Date.now();
    endLocal = toLocalInput(new Date(base + minutes * 60_000).toISOString());
  }

  // Bereiche des Hosts als Schnellwahl
  const areaPaths = $derived(single ? single.areas.flatMap((a) => a.paths) : []);

  function toggleList(lid: number, on: boolean) {
    exemptLists = on ? [...exemptLists, lid] : exemptLists.filter((x) => x !== lid);
  }

  function close() {
    dialog.close();
    onClose?.();
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    error = '';
    if (when === 1 && !startLocal) return void (error = t('Bitte den Beginn angeben.'));
    if (scope === 1 && !paths.length) return void (error = t('Bitte mindestens einen Pfad angeben.'));
    const body: MaintenancePlan = {
      start: when === 1 ? fromLocalInput(startLocal) : null,
      end: fromLocalInput(endLocal),
      reason,
      contact,
      paths: scope === 1 ? paths : [],
      exempt_paths: exemptPaths,
      exempt_list_ids: exemptLists,
      exempt_internal: exemptInternal,
      exempt_host_devices: exemptHostDevices,
      exempt_admin_devices: exemptAdminDevices,
      template_id: pageKind === 0 ? templateId : null,
      page: pageKind === 1 ? page : null
    };
    busy = true;
    try {
      const r = single
        ? await api.put<MaintenanceApplied>(`/hosts/${single.id}/maintenance`, body)
        : await api.post<MaintenanceApplied>('/maintenance/hosts', { ...body, host_ids: hosts.map((h) => h.id) });
      const active = r.hosts.filter((h) => h.active).length;
      toasts.show(
        'ok',
        active
          ? t('Wartung für {0} Host(s) gestartet.', active)
          : t('Wartung für {0} Host(s) geplant.', r.hosts.length)
      );
      if (r.errors.length) toasts.show('warn', t('Nicht übertragen: {0}', r.errors.join('; ')), 12000);
      dialog.close();
      onDone?.(r);
    } catch (err) {
      error = err instanceof Error ? err.message : String(err);
    } finally {
      busy = false;
    }
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<dialog bind:this={dialog} class="dialog" aria-labelledby="{id}-title" onclose={() => onClose?.()} onkeydown={(e) => e.key === 'Escape' && close()}>
  <form class="body" onsubmit={submit}>
    <header class="row">
      <h2 id="{id}-title">
        {single ? t('Wartung für {0}', single.domain) : t('Wartung für {0} Hosts', hosts.length)}
      </h2>
      <span class="spacer"></span>
      <Button variant="ghost" size="sm" icon="close" label={t('Schließen')} onClick={close} />
    </header>
    {#if !single}
      <p class="muted small mono hosts">{hosts.map((h) => h.domain).join(', ')}</p>
    {/if}

    {#if !loaded}
      <p class="muted">{t('Lädt …')}</p>
    {:else}
      <section class="group" aria-labelledby="{id}-when">
        <h3 id="{id}-when">{t('Wann')}</h3>
        <SegmentedControl groupLabel={t('Beginn')} options={[t('Sofort'), t('Geplant')]} bind:selected={when} />
        <div class="grid2">
          {#if when === 1}
            <label class="field">{t('Beginn')}<input class="input" type="datetime-local" bind:value={startLocal} required /></label>
          {/if}
          <label class="field">
            {t('Ende (leer = bis zum Beenden von Hand)')}
            <input class="input" type="datetime-local" bind:value={endLocal} />
          </label>
        </div>
        <div class="row quick">
          <span class="muted small">{t('Dauer:')}</span>
          <Button variant="secondary" size="sm" label={t('30 Min.')} onClick={() => endIn(30)} />
          <Button variant="secondary" size="sm" label={t('1 Std.')} onClick={() => endIn(60)} />
          <Button variant="secondary" size="sm" label={t('2 Std.')} onClick={() => endIn(120)} />
          <Button variant="secondary" size="sm" label={t('1 Tag')} onClick={() => endIn(1440)} />
          {#if endLocal}<Button variant="ghost" size="sm" label={t('ohne Ende')} onClick={() => (endLocal = '')} />{/if}
        </div>
        <p class="muted small">{t('Nach dem Ende geht der Host von selbst wieder auf normal. Zeiten in der Zeitzone dieses Browsers.')}</p>
      </section>

      <section class="group" aria-labelledby="{id}-scope">
        <h3 id="{id}-scope">{t('Bereich')}</h3>
        <SegmentedControl groupLabel={t('Bereich')} options={[t('Ganzer Host'), t('Nur bestimmte Pfade')]} bind:selected={scope} />
        {#if scope === 1}
          <ChipInput label={t('Pfade in Wartung')} placeholder={t('/admin/*')} bind:values={paths} />
          {#if areaPaths.length}
            <div class="row">
              <span class="muted small">{t('Aus den Bereichen:')}</span>
              {#each areaPaths as p (p)}
                <Button variant="ghost" size="sm" label={p} onClick={() => (paths = [...new Set([...paths, p])])} />
              {/each}
            </div>
          {/if}
        {/if}
      </section>

      <section class="group" aria-labelledby="{id}-info">
        <h3 id="{id}-info">{t('Angaben für die Seite')}</h3>
        <div class="grid2">
          <label class="field">{t('Grund ({{grund}})')}<input class="input" bind:value={reason} maxlength="500" placeholder={t('Update auf die neue Version')} /></label>
          <label class="field">{t('Kontakt ({{kontakt}})')}<input class="input" bind:value={contact} maxlength="200" placeholder={t('it@beispiel.de')} /></label>
        </div>
      </section>

      <section class="group" aria-labelledby="{id}-exempt">
        <h3 id="{id}-exempt">{t('Ausnahmen – erreichen den Dienst trotzdem')}</h3>
        <label class="check"><input type="checkbox" bind:checked={exemptAdminDevices} />{t('Geräte mit Zugriff auf Tesseract (Admin-Geräte)')}</label>
        <label class="check"><input type="checkbox" bind:checked={exemptHostDevices} />{t('Freigegebene Geräte dieses Hosts (mTLS)')}</label>
        <label class="check"><input type="checkbox" bind:checked={exemptInternal} />{t('Interne Netze')}</label>
        {#each lists as l (l.id)}
          <label class="check">
            <input type="checkbox" checked={exemptLists.includes(l.id)} onchange={(e) => toggleList(l.id, e.currentTarget.checked)} />
            {l.name}{#if l.description}<span class="muted small"> · {l.description}</span>{/if}
          </label>
        {/each}
        <ChipInput label={t('Pfade ohne Wartung')} placeholder={t('/api/health')} bind:values={exemptPaths} />
      </section>

      <section class="group" aria-labelledby="{id}-page">
        <h3 id="{id}-page">{t('Wartungsseite')}</h3>
        <SegmentedControl groupLabel={t('Wartungsseite')} options={[t('Vorlage'), t('Eigene Seite für diesen Host')]} bind:selected={pageKind} />
        {#if pageKind === 0}
          <label class="field">
            {t('Vorlage')}
            <select class="input" bind:value={templateId}>
              {#each templates as tpl (tpl.id)}<option value={tpl.id}>{tpl.name}</option>{/each}
            </select>
            <span class="muted small">{t('Vorlagen bearbeiten unter Einstellungen › Wartungsseiten.')}</span>
          </label>
        {:else}
          <MaintenancePageEditor
            bind:page
            domain={single?.domain ?? hosts[0]?.domain}
            end={fromLocalInput(endLocal)}
            {reason}
            {contact}
          />
        {/if}
      </section>
    {/if}

    {#if error}<p class="bad small" role="alert">{error}</p>{/if}
    <footer class="row">
      <span class="spacer"></span>
      <Button variant="ghost" label={t('Abbrechen')} onClick={close} />
      <Button
        type="submit"
        label={busy ? t('Speichert …') : when === 1 ? t('Wartung planen') : t('Wartung starten')}
        disabled={busy || !loaded}
      />
    </footer>
  </form>
</dialog>

<style>
  .dialog {
    width: min(1100px, calc(100vw - 24px));
    max-height: calc(100vh - 24px);
    padding: 0;
    border-radius: 14px;
    border: 1px solid var(--border-input);
    background: var(--surface);
    color: var(--text);
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
  }
  .dialog::backdrop {
    background: rgba(0, 0, 0, 0.5);
  }
  .body {
    display: flex;
    flex-direction: column;
    gap: 18px;
    padding: 22px;
  }
  h2 {
    margin: 0;
    font-size: 18px;
    overflow-wrap: anywhere;
  }
  h3 {
    margin: 0;
    font-size: 14px;
    font-weight: 600;
  }
  .group {
    display: flex;
    flex-direction: column;
    gap: 10px;
    padding-top: 14px;
    border-top: 1px solid var(--border);
  }
  .grid2 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
    gap: 12px;
  }
  .quick {
    gap: 6px;
  }
  .hosts {
    margin: 0;
    overflow-wrap: anywhere;
  }
  p {
    margin: 0;
  }
  .small {
    font-size: 12px;
  }
  .bad {
    color: var(--bad-text);
  }
  footer {
    position: sticky;
    bottom: -22px;
    padding: 12px 0 0;
    background: var(--surface);
  }
  @media (max-width: 560px) {
    .body {
      padding: 16px;
    }
  }
</style>
