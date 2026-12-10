<script lang="ts">
  import { t } from '../lib/i18n';
  // Standorte einer Person (#52): Karte, Orte, Verlauf und Warnungen
  import AppShell from '../lib/components/AppShell.svelte';
  import PersonHeader from '../lib/components/PersonHeader.svelte';
  import Alert from '../lib/components/Alert.svelte';
  import Button from '../lib/components/Button.svelte';
  import StatusPill from '../lib/components/StatusPill.svelte';
  import SegmentedControl from '../lib/components/SegmentedControl.svelte';
  import ZoomMap from '../lib/components/ZoomMap.svelte';
  import LocationAlerts from '../lib/components/LocationAlerts.svelte';
  import {
    api,
    countryName,
    formatAgo,
    formatDate,
    placeLabel,
    type LocationSettings,
    type Person,
    type PersonLocations
  } from '../lib/api';
  import { fmt, logsHref } from '../lib/stats';
  import { labelTables } from '../lib/mobile';
  import { toasts } from '../lib/toast.svelte';

  let { params = {} }: { params?: Record<string, string> } = $props();
  const personId = $derived(Number(params.id));

  const RANGES = [7, 30, 90];
  let range = $state(1);
  let person = $state<Person | null>(null);
  let data = $state<PersonLocations | null>(null);
  let settings = $state<LocationSettings | null>(null);
  let error = $state('');
  let showAll = $state(false);

  async function load() {
    try {
      [person, data, settings] = await Promise.all([
        api.get<Person>(`/persons/${personId}`),
        api.get<PersonLocations>(`/persons/${personId}/locations?days=${RANGES[range]}`),
        api.get<LocationSettings>('/locations/settings')
      ]);
      error = '';
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }
  $effect(() => {
    void personId;
    load();
  });

  const points = $derived(
    (data?.places ?? [])
      .filter((p) => !p.net && (p.country || p.lat !== null))
      .map((p, i) => ({
        key: `${i}`,
        label: placeLabel(p, false),
        country: p.country ?? '',
        count: p.count,
        lat: p.lat ?? undefined,
        lon: p.lon ?? undefined
      }))
  );
  const openAlerts = $derived((data?.alerts ?? []).filter((a) => a.status === 'open'));
  const history = $derived(showAll ? (data?.history ?? []) : (data?.history ?? []).slice(0, 50));
  const suspended = $derived(person?.devices.filter((d) => d.suspended_at) ?? []);

  async function release(id: number, name: string) {
    try {
      await api.post(`/devices/${id}/unsuspend`);
      toasts.show('ok', t('{0} ist wieder freigegeben.', name));
      await load();
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
    }
  }
</script>

<AppShell active="users">
  <PersonHeader {personId} {person} tab="locations" />

  {#if error}<Alert tone="bad" title={t('Fehler')} text={error} />{/if}
  {#if data && !data.enabled}
    <Alert
      tone="info"
      title={t('Standorte sind abgeschaltet')}
      text={t('Tesseract erfasst keine Standorte und prüft keine Ortswechsel. Gespeicherte Standorte wurden beim Abschalten gelöscht.')}
      actionLabel={t('Einstellungen')}
      actionHref="#/settings"
    />
  {/if}

  {#each suspended as d (d.id)}
    <Alert
      tone="warn"
      title={t('„{0}“ ist vorläufig gesperrt', d.name)}
      text={t('{0} – seit {1}. Das Zertifikat bleibt gültig, Caddy lässt das Gerät aber nicht durch, bis du es freigibst.', d.suspend_reason || t('ohne Grund'), formatDate(d.suspended_at ?? null))}
    />
    <div class="row"><Button size="sm" label={t('„{0}“ freigeben', d.name)} onClick={() => release(d.id, d.name)} /></div>
  {/each}

  <div class="toolbar">
    <SegmentedControl groupLabel={t('Zeitraum')} options={[t('7 Tage'), t('30 Tage'), t('90 Tage')]} bind:selected={range} onChange={load} />
    <span class="muted small">{t('Daten werden so lange aufbewahrt wie die Logs.')}</span>
  </div>

  <section class="card" aria-labelledby="alerts-title">
    <div class="row">
      <h2 id="alerts-title">{t('Warnungen')}</h2>
      {#if openAlerts.length}<StatusPill tone="warn" label={t('{0} offen', openAlerts.length)} />{/if}
    </div>
    <LocationAlerts alerts={data?.alerts ?? []} knownDays={settings?.known_days ?? 14} onChange={load} />
  </section>

  <section class="card" aria-labelledby="map-title">
    <h2 id="map-title">{t('Karte')}</h2>
    {#if points.length}
      <ZoomMap {points} unit={t('Zugriffe')} label={t('Weltkarte: Orte, von denen {0} zugegriffen hat', person?.name ?? '')} />
    {:else}
      <p class="muted small">{t('Noch keine Orte mit Koordinaten – bekannte Netze (Heimnetz, VPN) stehen nicht auf der Karte.')}</p>
    {/if}
  </section>

  <section class="card" aria-labelledby="places-title">
    <h2 id="places-title">{t('Orte')}</h2>
    <div class="scroll" use:labelTables>
      <table class="table">
        <thead>
          <tr>
            <th>{t('Ort')}</th>
            <th>{t('Netzbetreiber')}</th>
            <th>{t('Geräte')}</th>
            <th class="num">{t('Zugriffe')}</th>
            <th>{t('Zuletzt')}</th>
          </tr>
        </thead>
        <tbody>
          {#each data?.places ?? [] as p, i (i)}
            <tr>
              <td>
                {#if p.net}<StatusPill tone="ok" label={p.net} dot={false} />{:else}{[p.city, p.country ? countryName(p.country) : null].filter(Boolean).join(', ') || '–'}{/if}
              </td>
              <td>
                {p.as_org ?? '–'}{#if p.asn}<span class="muted small mono"> {'AS' + p.asn}</span>{/if}
                {#if p.datacenter}<StatusPill tone="warn" label={t('Rechenzentrum')} dot={false} />{/if}
              </td>
              <td>{[...p.devices, ...(p.sources.includes('login') ? [t('Host-Anmeldung')] : [])].join(', ') || '–'}</td>
              <td class="num">{fmt(p.count)}</td>
              <td><time datetime={p.last_seen} title={formatDate(p.last_seen)}>{formatAgo(p.last_seen)}</time></td>
            </tr>
          {:else}
            <tr><td colspan="5" class="muted">{t('Keine Zugriffe in diesem Zeitraum.')}</td></tr>
          {/each}
        </tbody>
      </table>
    </div>
  </section>

  <section class="card" aria-labelledby="history-title">
    <h2 id="history-title">{t('Verlauf')}</h2>
    <p class="muted small">{t('Je Gerät, IP-Adresse und Stunde ein Eintrag.')}</p>
    <div class="scroll" use:labelTables>
      <table class="table">
        <thead>
          <tr>
            <th>{t('Zeit')}</th>
            <th>{t('Ort')}</th>
            <th>{t('IP-Adresse')}</th>
            <th>{t('Gerät')}</th>
            <th>{t('Host')}</th>
            <th class="num">{t('Zugriffe')}</th>
          </tr>
        </thead>
        <tbody>
          {#each history as h, i (i)}
            <tr>
              <td><time datetime={h.first_seen}>{formatDate(h.first_seen)}</time></td>
              <td>{placeLabel(h)}</td>
              <td class="mono">
                {#if h.source === 'mtls'}
                  <a href={logsHref(new Date(h.hour), new Date(new Date(h.hour).getTime() + 3_600_000), 'ip:' + h.ip)}>{h.ip}</a>
                {:else}{h.ip}{/if}
              </td>
              <td>{h.device ?? (h.source === 'login' ? t('Host-Anmeldung') : '–')}</td>
              <td class="mono small">{h.host || '–'}</td>
              <td class="num">{fmt(h.count)}</td>
            </tr>
          {:else}
            <tr><td colspan="6" class="muted">{t('Keine Zugriffe in diesem Zeitraum.')}</td></tr>
          {/each}
        </tbody>
      </table>
    </div>
    {#if !showAll && (data?.history.length ?? 0) > 50}
      <div class="row"><Button variant="ghost" size="sm" label={t('Alle {0} zeigen', data?.history.length ?? 0)} onClick={() => (showAll = true)} /></div>
    {/if}
  </section>
</AppShell>

<style>
  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 14px;
  }
  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
  }
  h2 {
    margin: 0 0 10px;
    font-size: 15px;
    font-weight: 600;
  }
  .row h2 {
    margin: 0;
  }
  .card {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .scroll {
    overflow-x: auto;
  }
  .num {
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .muted {
    color: var(--text-muted);
  }
  .small {
    font-size: 13px;
  }
  .mono {
    font-family: var(--font-mono);
  }
</style>
