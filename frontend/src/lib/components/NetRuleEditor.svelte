<script lang="ts">
  import { t } from '../i18n';
  /**
   * Sicherheit je nach Netz (Erweitert): eigene Netze des Hosts und Regeln in fester
   * Reihenfolge (Netz → Einstellungen). Die erste passende Regel gilt, sonst „Alle anderen“ =
   * die Einstellungen des Hosts. null/„wie Host“ = Einstellung des Hosts.
   */
  import Button from './Button.svelte';
  import ChipInput from './ChipInput.svelte';
  import type { Group, HostNetwork, IpList, NetRuleInput, Person } from '../api';

  interface Props {
    rules: NetRuleInput[];
    networks: HostNetwork[];
    lists: IpList[];
    groups: Group[];
    persons: Person[];
    autheliaAvailable: boolean;
    loginAvailable: boolean;
  }

  let {
    rules = $bindable(),
    networks = $bindable(),
    lists,
    groups,
    persons,
    autheliaAvailable,
    loginAvailable
  }: Props = $props();

  function addRule() {
    rules = [
      ...rules,
      {
        list_ids: [],
        own_networks: [],
        access: null,
        grant_group_ids: [],
        grant_person_ids: [],
        waf_mode: null,
        waf_paranoia: null,
        login: null,
        authelia: null
      }
    ];
  }

  function move(i: number, d: -1 | 1) {
    const j = i + d;
    if (j < 0 || j >= rules.length) return;
    const next = [...rules];
    [next[i], next[j]] = [next[j], next[i]];
    rules = next;
  }

  function addNetwork() {
    networks = [...networks, { name: '', entries: [], note: '' }];
  }

  function removeNetwork(i: number) {
    const name = networks[i].name;
    networks = networks.filter((_, j) => j !== i);
    // Regeln verweisen per Name auf eigene Netze
    for (const r of rules) r.own_networks = r.own_networks.filter((n) => n !== name);
  }

  function renameNetwork(i: number, name: string) {
    const old = networks[i].name;
    networks[i].name = name;
    for (const r of rules) r.own_networks = r.own_networks.map((n) => (n === old ? name : n));
  }

  const ruleLabel = (r: NetRuleInput) =>
    [...lists.filter((l) => r.list_ids.includes(l.id)).map((l) => l.name), ...r.own_networks].join(', ');

  const toSel = (v: unknown) => (v === null || v === undefined ? '' : String(v));
  const fromSel = <T,>(v: string, map: (s: string) => T): T | null => (v === '' ? null : map(v));
  const validNetworks = $derived(networks.filter((n) => n.name.trim() && n.entries.length));
</script>

<div class="editor">
  <section class="block" aria-labelledby="own-nets-title">
    <h3 id="own-nets-title">{t('Eigene Netze dieses Hosts')}</h3>
    <p class="muted small">{t('Zusätzlich zu den zentralen Netzen unter Einstellungen › Integrationen – nur für diesen Host.')}</p>
    {#each networks as n, i (i)}
      <div class="net">
        <div class="grid">
          <label class="field">
            {t('Name')}
            <input class="input" maxlength="64" value={n.name} oninput={(e) => renameNetwork(i, e.currentTarget.value)} placeholder={t('z. B. IoT')} />
          </label>
          <label class="field">
            {t('Notiz (optional)')}
            <input class="input" maxlength="255" bind:value={n.note} placeholder={t('z. B. VLAN 20, Switch im Keller')} />
          </label>
        </div>
        <div class="field">
          {t('Bereiche (IP oder Netz)')}
          <ChipInput bind:values={n.entries} label={t('Bereich hinzufügen')} placeholder="10.0.20.0/24" />
        </div>
        {#if !n.name.trim() || !n.entries.length}<span class="field-error">{t('Name und mindestens ein Bereich.')}</span>{/if}
        <div class="row"><span class="spacer"></span><Button variant="ghost" size="sm" label={t('Netz entfernen')} onClick={() => removeNetwork(i)} /></div>
      </div>
    {/each}
    <div class="row"><Button variant="secondary" size="sm" icon="plus" label={t('Eigenes Netz')} onClick={addNetwork} /></div>
  </section>

  <section class="block" aria-labelledby="rules-title">
    <h3 id="rules-title">{t('Regeln')}</h3>
    {#each rules as r, i (i)}
      <section class="rule" aria-label={t('Regel {0}', i + 1)}>
        <div class="head">
          <strong>{t('{0}. {1}', i + 1, ruleLabel(r) || t('Netz wählen'))}</strong>
          <span class="spacer"></span>
          <Button variant="ghost" size="sm" label="↑" disabled={i === 0} onClick={() => move(i, -1)} />
          <Button variant="ghost" size="sm" label="↓" disabled={i === rules.length - 1} onClick={() => move(i, 1)} />
          <Button variant="ghost" size="sm" label={t('Entfernen')} onClick={() => (rules = rules.filter((_, j) => j !== i))} />
        </div>

        <fieldset>
          <legend>{t('Aus diesen Netzen')}</legend>
          <div class="chips">
            {#each lists as l (l.id)}
              <label class="chip" class:on={r.list_ids.includes(l.id)} title={l.description || l.entries.join(', ')}>
                <input type="checkbox" value={l.id} bind:group={r.list_ids} />{l.name}
              </label>
            {/each}
            {#each validNetworks as n (n.name)}
              <label class="chip own" class:on={r.own_networks.includes(n.name)} title={n.note || n.entries.join(', ')}>
                <input type="checkbox" value={n.name} bind:group={r.own_networks} />{n.name}
              </label>
            {/each}
          </div>
          {#if !lists.length && !validNetworks.length}
            <span class="muted small">{t('Noch keine Netze – oben ein eigenes anlegen oder unter Einstellungen › Integrationen zentral.')}</span>
          {/if}
          {#if !r.list_ids.length && !r.own_networks.length}<span class="field-error">{t('Mindestens ein Netz.')}</span>{/if}
        </fieldset>

        <div class="grid">
          <label class="field">
            {t('Zugriff')}
            <select class="input" value={toSel(r.access)} onchange={(e) => (r.access = fromSel(e.currentTarget.value, (s) => s as 'public' | 'mtls' | 'deny'))}>
              <option value="">{t('wie Host')}</option>
              <option value="public">{t('Öffentlich')}</option>
              <option value="mtls">{t('Nur mit Zertifikat')}</option>
              <option value="deny">{t('Gesperrt')}</option>
            </select>
          </label>
          {#if r.access !== 'deny'}
            <label class="field">
              {t('Coraza WAF')}
              <select class="input" value={toSel(r.waf_mode)} onchange={(e) => (r.waf_mode = fromSel(e.currentTarget.value, (s) => s as 'off' | 'detect' | 'block'))}>
                <option value="">{t('wie Host')}</option>
                <option value="off">{t('Aus')}</option>
                <option value="detect">{t('Nur protokollieren')}</option>
                <option value="block">{t('Blockieren')}</option>
              </select>
            </label>
            <label class="field">
              {t('Paranoia-Level')}
              <select class="input" value={toSel(r.waf_paranoia)} onchange={(e) => (r.waf_paranoia = fromSel(e.currentTarget.value, Number))}>
                <option value="">{t('wie Host')}</option>
                {#each [1, 2, 3, 4] as p (p)}<option value={String(p)}>{p}</option>{/each}
              </select>
            </label>
            <label class="field">
              {t('Host-Anmeldung')}
              <select class="input" value={toSel(r.login)} onchange={(e) => (r.login = fromSel(e.currentTarget.value, (s) => s === 'true'))}>
                <option value="">{t('wie Host')}</option>
                <option value="true" disabled={!loginAvailable}>{t('mit Anmeldung')}</option>
                <option value="false">{t('ohne Anmeldung')}</option>
              </select>
            </label>
            <label class="field">
              {t('Authelia')}
              <select class="input" value={toSel(r.authelia)} onchange={(e) => (r.authelia = fromSel(e.currentTarget.value, (s) => s === 'true'))}>
                <option value="">{t('wie Host')}</option>
                <option value="true" disabled={!autheliaAvailable}>{t('Login über Authelia')}</option>
                <option value="false">{t('ohne Login')}</option>
              </select>
            </label>
          {/if}
        </div>

        {#if r.access === 'mtls'}
          <fieldset>
            <legend>{t('Freigegeben für (leer = wie Host)')}</legend>
            <div class="chips">
              {#each groups as g (g.id)}
                <label class="chip" class:on={r.grant_group_ids.includes(g.id)}>
                  <input type="checkbox" value={g.id} bind:group={r.grant_group_ids} />{t('Gruppe {0}', g.name)}
                </label>
              {/each}
              {#each persons as p (p.id)}
                <label class="chip" class:on={r.grant_person_ids.includes(p.id)}>
                  <input type="checkbox" value={p.id} bind:group={r.grant_person_ids} />{p.name}
                </label>
              {/each}
            </div>
          </fieldset>
        {/if}
      </section>
    {/each}

    <div class="rule rest">
      <strong>{t('Alle anderen')}</strong>
      <span class="muted small">{t('Die Einstellungen des Hosts auf dieser Seite und unter Zugriff.')}</span>
    </div>
    <div class="row">
      <Button variant="secondary" size="sm" icon="plus" label={t('Regel hinzufügen')} onClick={addRule} />
      <span class="muted small">{t('Die erste passende Regel gilt – Reihenfolge mit ↑ ↓.')}</span>
    </div>
  </section>
</div>

<style>
  .editor {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  .block {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  h3 {
    margin: 0;
    font-size: 14px;
  }
  .net,
  .rule {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 14px;
    border-radius: var(--radius-md);
    background: var(--bg);
    border: 1px solid var(--border-input);
  }
  .rest {
    flex-direction: row;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 8px;
    border-style: dashed;
  }
  .head {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 10px;
  }
  fieldset {
    margin: 0;
    padding: 0;
    border: none;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  legend {
    padding: 0;
    margin-bottom: 8px;
    font-size: 13px;
    color: var(--text-muted);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 32px;
    padding: 0 12px;
    border-radius: var(--radius-pill);
    background: var(--surface-raised);
    font-size: 13px;
    font-weight: 500;
    cursor: pointer;
  }
  .chip.own {
    border: 1px dashed var(--border-input);
  }
  .chip.on {
    background: var(--accent-soft);
    color: var(--accent-text);
  }
  .chip input {
    margin: 0;
    accent-color: var(--accent);
  }
  .small {
    font-size: 12px;
  }
</style>
