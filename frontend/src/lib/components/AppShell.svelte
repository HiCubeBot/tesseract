<script lang="ts">
  import type { Snippet } from 'svelte';
  import { t } from '../i18n';
  import Sidebar from './Sidebar.svelte';
  import { labelTables } from '../mobile';

  type NavId =
    | 'main'
    | 'hosts'
    | 'certificates'
    | 'users'
    | 'devices'
    | 'access'
    | 'nodes'
    | 'stats'
    | 'audit'
    | 'settings'
    | 'me'
    | 'profile'
    | 'waf';

  interface Props {
    active: NavId;
    children: Snippet;
  }

  let { active, children }: Props = $props();

  // Schmale Bildschirme: Seitenleiste als ausklappbares Menü hinter der Kopfleiste
  let open = $state(false);

  function close() {
    open = false;
  }

  $effect(() => {
    window.addEventListener('hashchange', close);
    return () => window.removeEventListener('hashchange', close);
  });

  // Kein Scrollen der Seite hinter dem offenen Menü
  $effect(() => {
    document.body.classList.toggle('nav-open', open);
    return () => document.body.classList.remove('nav-open');
  });

  function onkey(e: KeyboardEvent) {
    if (open && e.key === 'Escape') close();
  }
</script>

<svelte:window onkeydown={onkey} />

<div class="shell">
  <header class="topbar">
    <button
      type="button"
      class="burger"
      aria-label={open ? t('Menü schließen') : t('Menü öffnen')}
      aria-expanded={open}
      aria-controls="main-nav"
      onclick={() => (open = !open)}
    >
      <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        {#if open}<path d="M6 6l12 12M18 6L6 18" />{:else}<path d="M4 7h16M4 12h16M4 17h16" />{/if}
      </svg>
    </button>
    <a href="#/" class="brand">
      <span class="logo">
        <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" style="stroke: var(--bg)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3h18v18H3z"></path><path d="M8 8h8v8H8z"></path><path d="M3 3l5 5M21 3l-5 5M3 21l5-5M21 21l-5-5"></path></svg>
      </span>
      {t('Tesseract')}
    </a>
  </header>
  {#if open}
    <button type="button" class="backdrop" aria-label={t('Menü schließen')} tabindex="-1" onclick={close}></button>
  {/if}
  <div class="side" class:open id="main-nav"><Sidebar {active} /></div>
  <main use:labelTables>{@render children()}</main>
</div>

<style>
  .shell {
    min-height: 100vh;
    display: flex;
    background: var(--bg);
    color: var(--text);
    font-family: var(--font-sans);
    font-size: 14px;
  }
  .side {
    flex: 0 0 240px;
    display: flex;
    background: var(--sidebar);
    border-right: 1px solid var(--border);
    position: sticky;
    top: 0;
    height: 100vh;
    align-self: flex-start;
    overflow-y: auto;
  }
  main {
    flex: 1 1 0;
    min-width: 0;
    padding: 24px 32px;
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  .topbar,
  .backdrop {
    display: none;
  }

  /* Handy und Tablet hochkant: Kopfleiste mit Menüknopf, Seitenleiste fährt von links herein */
  @media (max-width: 819px) {
    .shell {
      flex-direction: column;
    }
    .topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      display: flex;
      align-items: center;
      gap: 8px;
      min-height: 56px;
      padding: 6px 12px;
      padding-top: max(6px, env(safe-area-inset-top));
      background: var(--sidebar);
      border-bottom: 1px solid var(--border);
    }
    .burger {
      width: 44px;
      height: 44px;
      display: flex;
      align-items: center;
      justify-content: center;
      border: none;
      border-radius: var(--radius);
      background: transparent;
      color: var(--text);
      cursor: pointer;
    }
    .burger:hover {
      background: var(--surface-hover);
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 8px;
      min-height: 44px;
      color: var(--text);
      font-weight: 700;
      font-size: 15px;
      text-decoration: none;
    }
    .logo {
      width: 26px;
      height: 26px;
      border-radius: 7px;
      background: var(--text);
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .side {
      position: fixed;
      z-index: 50;
      top: 0;
      left: 0;
      bottom: 0;
      width: min(300px, 86vw);
      height: 100vh;
      height: 100dvh;
      transform: translateX(-100%);
      visibility: hidden;
      transition:
        transform 0.2s ease,
        visibility 0.2s;
      box-shadow: 0 0 40px rgba(0, 0, 0, 0.35);
    }
    .side.open {
      transform: none;
      visibility: visible;
    }
    .backdrop {
      display: block;
      position: fixed;
      inset: 0;
      z-index: 40;
      border: none;
      padding: 0;
      background: rgba(0, 0, 0, 0.5);
    }
    main {
      padding: 20px 16px;
      padding-bottom: max(24px, env(safe-area-inset-bottom));
    }
  }
  @media (max-width: 819px) and (prefers-reduced-motion: reduce) {
    .side {
      transition: none;
    }
  }
</style>
