<script lang="ts">
  // Nutzer › Person › Statistik (#53)
  import AppShell from '../lib/components/AppShell.svelte';
  import PersonHeader from '../lib/components/PersonHeader.svelte';
  import PersonStatsView from '../lib/components/PersonStatsView.svelte';
  import { api, type Person } from '../lib/api';
  import { session } from '../lib/session.svelte';

  let { params = {} }: { params?: Record<string, string> } = $props();
  const personId = $derived(Number(params.id));
  let person = $state<Person | null>(null);

  $effect(() => {
    api.get<Person>(`/persons/${personId}`).then(
      (p) => (person = p),
      () => (person = null)
    );
  });
</script>

<AppShell active="users">
  <PersonHeader {personId} {person} tab="stats" />
  {#key personId}
    <PersonStatsView
      endpoint={`/stats/person?person_id=${personId}`}
      links={session.isAdmin}
      locationsHref={session.isAdmin ? `#/users/${personId}/locations` : ''}
    />
  {/key}
</AppShell>
