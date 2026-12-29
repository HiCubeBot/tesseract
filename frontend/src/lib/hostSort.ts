// Sortierung der Hostliste (#69): reine Funktionen, die Auswahl liegt im Browser
import type { Host } from './api';

export type SortKey = 'domain' | 'target' | 'node' | 'access' | 'requests' | 'status';
export type SortDir = 'asc' | 'desc';
export interface Sort {
  key: SortKey;
  dir: SortDir;
}

export const SORT_KEYS: SortKey[] = ['domain', 'target', 'node', 'access', 'requests', 'status'];
export const DEFAULT_SORT: Sort = { key: 'domain', dir: 'asc' };
const STORAGE_KEY = 'tesseract-hosts-sort';

/** Anfragen: die meisten zuerst, alles andere aufsteigend */
export const firstDir = (key: SortKey): SortDir => (key === 'requests' ? 'desc' : 'asc');

const byText = new Intl.Collator('de', { numeric: true, sensitivity: 'base' }).compare;

/** IP-Adresse → vergleichbarer Schlüssel nach Zahlenwert (IPv4 vor IPv6); null = Name */
function ipKey(host: string): string | null {
  const v4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
  if (v4) return '4' + v4.slice(1).map((n) => n.padStart(3, '0')).join('');
  if (!host.includes(':')) return null;
  const [head, tail] = host.toLowerCase().split('::');
  const a = head ? head.split(':') : [];
  const b = tail ? tail.split(':') : [];
  const zeros = tail === undefined ? 0 : Math.max(0, 8 - a.length - b.length);
  return '6' + [...a, ...Array<string>(zeros).fill('0'), ...b].map((g) => g.padStart(4, '0')).join('');
}

/** IP-Adressen nach Zahlenwert vor Namen */
export function compareAddress(a: string, b: string): number {
  const ka = ipKey(a);
  const kb = ipKey(b);
  if (ka && kb) return ka < kb ? -1 : ka > kb ? 1 : 0;
  if (ka || kb) return ka ? -1 : 1;
  return byText(a, b);
}

const accessRank = (h: Host) => (h.internal ? 2 : 0) + (h.access === 'mtls' ? 1 : 0);

export interface SortData {
  /** Anfragen der letzten 24 Stunden */
  requests: (h: Host) => number;
  /** Uptime-Monitor: Ziel gerade nicht erreichbar */
  down: (h: Host) => boolean;
}

/** nicht erreichbar, Wartung, aktiv, Entwurf, deaktiviert */
function statusRank(h: Host, down: SortData['down']): number {
  if (h.draft) return 3;
  if (!h.enabled) return 4;
  if (h.maintenance_active) return 1;
  return down(h) ? 0 : 2;
}

export function sortHosts(hosts: Host[], sort: Sort, data: SortData): Host[] {
  const compare: Record<SortKey, (a: Host, b: Host) => number> = {
    domain: () => 0,
    target: (a, b) => compareAddress(a.upstream_host, b.upstream_host) || a.upstream_port - b.upstream_port,
    node: (a, b) => byText(a.node.name, b.node.name),
    access: (a, b) => accessRank(a) - accessRank(b),
    requests: (a, b) => data.requests(a) - data.requests(b),
    status: (a, b) => statusRank(a, data.down) - statusRank(b, data.down)
  };
  const sign = sort.dir === 'desc' ? -1 : 1;
  return [...hosts].sort((a, b) => {
    if (sort.key === 'domain') return sign * byText(a.domain, b.domain);
    // gleiche Werte: immer nach Domain, damit die Reihenfolge stabil bleibt
    return sign * compare[sort.key](a, b) || byText(a.domain, b.domain);
  });
}

export function loadSort(): Sort {
  try {
    const s = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '') as Sort;
    if (SORT_KEYS.includes(s.key) && (s.dir === 'asc' || s.dir === 'desc')) return { key: s.key, dir: s.dir };
  } catch {
    // nichts oder Unbrauchbares gespeichert
  }
  return { ...DEFAULT_SORT };
}

export function saveSort(sort: Sort): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(sort));
  } catch {
    // ohne Speicher gilt die Auswahl bis zum Neuladen
  }
}
