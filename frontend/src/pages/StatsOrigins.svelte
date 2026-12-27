<script lang="ts">
  // Statistik › Absender: von wem die Anfragen kommen (KI, Suchmaschinen, Scanner, Firmen)
  import { t } from '../lib/i18n';
  import AppShell from '../lib/components/AppShell.svelte';
  import PageHeader from '../lib/components/PageHeader.svelte';
  import StatsTabs from '../lib/components/StatsTabs.svelte';
  import RangeBar from '../lib/components/RangeBar.svelte';
  import OriginsPanel from '../lib/components/OriginsPanel.svelte';
  import { TimeView } from '../lib/timeview.svelte';
  import { api, type NodeInfo } from '../lib/api';
  import type { View } from '../lib/stats';

  const tv = new TimeView(['24h', '7d', '30d']);
  const view = $derived(tv.value as View);
  let node = $state('');
  let nodes = $state<NodeInfo[]>([]);
  api.get<NodeInfo[]>('/nodes').then((n) => (nodes = n.filter((x) => x.state !== 'pending')), () => {});
</script>

<AppShell active="stats">
  <PageHeader title={t('Statistik')} subtitle={t('Von wem die Anfragen kommen: Menschen, KI, Suchmaschinen, Scanner und Firmen.')} />
  <StatsTabs current="#/stats-origins" />
  <div class="row">
    <RangeBar {tv} labels={[t('Letzte 24 Stunden'), t('7 Tage'), t('30 Tage')]} />
    <label class="node-select">
      <span>{t('Node')}</span>
      <select class="input" bind:value={node}>
        <option value="">{t('Alle Nodes')}</option>
        {#each nodes as n (n.id)}<option value={n.name}>{n.name}</option>{/each}
      </select>
    </label>
  </div>
  <OriginsPanel {view} {node} />
</AppShell>

<style>
  .node-select {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
  }
</style>
