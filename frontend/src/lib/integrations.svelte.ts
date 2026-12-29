/** Verbindungsstand der eingebundenen Dienste (Einstellungen › Integrationen, #73). */
import { api } from './api';

export type Kind = 'preview' | 'anubis' | 'authelia' | 'logstore' | 'cloudflare';

export interface Result {
  node: string;
  status: 'ok' | 'bad' | 'unknown';
  text: string;
  hint: string;
  version: string;
  at: string;
}

export interface State {
  configured: boolean;
  results: Result[];
}

export interface Draft {
  url?: string;
  logs_kind?: string;
  tenant?: string;
}

class Integrations {
  states = $state<Partial<Record<Kind, State>>>({});
  /** Ergebnis für eine noch nicht gespeicherte Adresse */
  drafts = $state<Partial<Record<Kind, { key: string; results: Result[] }>>>({});
  busy = $state<Partial<Record<Kind, boolean>>>({});
  errors = $state<Partial<Record<Kind, string>>>({});

  async load() {
    this.states = await api.get<Record<Kind, State>>('/integrations');
  }

  /** Letzten Stand zeigen und im Hintergrund auffrischen, was älter als eine Minute ist. */
  async open(kinds: Kind[]) {
    this.drafts = {};
    this.errors = {};
    try {
      await this.load();
    } catch {
      return; // die Seite selbst geht auch ohne den Stand
    }
    for (const k of kinds) {
      const s = this.states[k];
      const stale = !s?.results.length || s.results.some((r) => Date.now() - new Date(r.at).getTime() > 60_000);
      if (s?.configured && stale) void this.test(k);
    }
  }

  /** Nach dem Speichern: neu eingetragene Adressen gleich prüfen. */
  async saved(kinds: Kind[]) {
    for (const k of kinds) delete this.drafts[k];
    try {
      await this.load();
    } catch {
      return;
    }
    for (const k of kinds) {
      const s = this.states[k];
      if (s?.configured && !s.results.length) void this.test(k);
    }
  }

  async test(kind: Kind, draft: Draft = {}) {
    if (this.busy[kind]) return;
    this.busy[kind] = true;
    delete this.errors[kind];
    try {
      const r = await api.post<State & { saved: boolean }>(`/integrations/${kind}/test`, draft);
      if (r.saved) {
        this.states[kind] = { configured: r.configured, results: r.results };
        delete this.drafts[kind];
      } else {
        this.drafts[kind] = { key: JSON.stringify(draft), results: r.results };
      }
    } catch (e) {
      this.errors[kind] = e instanceof Error ? e.message : String(e);
    } finally {
      this.busy[kind] = false;
    }
  }
}

export const integrations = new Integrations();
