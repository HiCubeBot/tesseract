<script lang="ts">
  // Notizen zu einem Host: kurze Stichpunkte, werden sofort gespeichert (keine neue Version)
  import { t } from '../i18n';
  import { api, type Host } from '../api';
  import { toasts } from '../toast.svelte';
  import Icon from './Icon.svelte';

  let { host, onChange }: { host: Host; onChange?: (notes: string[]) => void } = $props();
  let text = $state('');
  let busy = $state(false);

  async function save(notes: string[]): Promise<boolean> {
    busy = true;
    try {
      const r = await api.put<{ notes: string[] }>(`/hosts/${host.id}/notes`, { notes });
      onChange?.(r.notes);
      return true;
    } catch (e) {
      toasts.show('bad', e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      busy = false;
    }
  }

  async function add(e: SubmitEvent) {
    e.preventDefault();
    const note = text.trim();
    if (note && !busy && (await save([...host.notes, note]))) text = '';
  }
</script>

<section class="card" aria-labelledby="notes-title">
  <h2 id="notes-title">{t('Notizen')}</h2>
  <p class="muted small">{t('Besonderheiten als kurze Stichpunkte, z. B. wo die Zugangsdaten liegen. Nur Anzeige, wird nicht übertragen.')}</p>
  {#if host.notes.length}
    <ul>
      {#each host.notes as note, i (i)}
        <li>
          <span>{note}</span>
          <button type="button" disabled={busy} title={t('Notiz löschen')} aria-label={t('Notiz „{0}“ löschen', note)} onclick={() => save(host.notes.filter((_, n) => n !== i))}>
            <Icon name="close" size={14} strokeWidth={2} />
          </button>
        </li>
      {/each}
    </ul>
  {/if}
  <form onsubmit={add}>
    <input class="input" maxlength="500" bind:value={text} placeholder={t('Notiz hinzufügen, Enter speichert')} aria-label={t('Neue Notiz')} />
  </form>
</section>

<style>
  .small {
    font-size: 13px;
    margin: 0;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
  }
  li {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    padding: 6px 0;
    border-top: 1px solid var(--border);
    font-size: 14px;
  }
  li span {
    flex: 1;
    min-width: 0;
    padding: 4px 0;
    overflow-wrap: anywhere;
  }
  li button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    border: none;
    border-radius: var(--radius);
    background: transparent;
    color: var(--text-muted);
    cursor: pointer;
  }
  li button:hover {
    color: var(--bad-text);
    background: var(--surface-hover);
  }
  @media (pointer: coarse) {
    li button {
      width: 44px;
      height: 44px;
    }
    li span {
      padding: 12px 0;
    }
  }
  .input {
    width: 100%;
  }
</style>
