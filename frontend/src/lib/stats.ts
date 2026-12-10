/** Hilfen für die Statistik-Seiten: UTC-Stunden-Buckets in Ortszeit zusammenfassen. */

import { locale, t } from './i18n';
export type Range = '24h' | '7d' | '30d';
/** Eigener Ausschnitt (#51) */
export interface Span {
  from: Date;
  to: Date;
}
/** Zeitraum einer Statistik-Seite: fester Bereich oder eigener Ausschnitt */
export type View = Range | Span;

export interface Bucket {
  start: Date;
  /** Ende (exklusiv) – für Auswahl und Logs aus genau diesem Fenster */
  end?: Date;
  label: string;
  title: string;
  values: Record<string, number>;
  /** enthält „jetzt“ (letzter Wert eines laufenden Zeitraums) */
  now?: boolean;
}

const MIN = 60e3;
const HOUR = 3600e3;
const DAY = 24 * HOUR;
const STEP: Record<Range, number> = { '24h': HOUR, '7d': 6 * HOUR, '30d': DAY };
const COUNT: Record<Range, number> = { '24h': 24, '7d': 28, '30d': 30 };

export const isSpan = (v: View | string): v is Span => typeof v === 'object' && v !== null;

/** Schrittweite der Anzeige: kurze Ausschnitte in Minuten bzw. 5 Minuten (wie der Server) */
export function stepOf(view: View): number {
  if (!isSpan(view)) return STEP[view];
  const span = view.to.getTime() - view.from.getTime();
  if (span <= 2 * HOUR) return MIN;
  if (span <= 8 * HOUR) return 5 * MIN;
  if (span <= 2 * DAY) return HOUR;
  if (span <= 8 * DAY) return 6 * HOUR;
  return DAY;
}

/** „pro …“ für Überschriften */
export function stepLabel(view: View): string {
  const s = stepOf(view);
  return s === MIN ? t('Minute') : s === 5 * MIN ? t('5 Minuten') : s === HOUR ? t('Stunde') : s === 6 * HOUR ? t('6 Stunden') : t('Tag');
}

function floorLocal(d: Date, step: number): Date {
  // Minuten-Schritte an der Epoche (Zeitzonen sind Vielfache von 15 Minuten)
  if (step < HOUR) return new Date(Math.floor(d.getTime() / step) * step);
  const x = new Date(d);
  x.setMinutes(0, 0, 0);
  if (step === 6 * HOUR) x.setHours(Math.floor(x.getHours() / 6) * 6);
  if (step === DAY) x.setHours(0);
  return x;
}

function next(d: Date, step: number): Date {
  // Tage über die Zeitumstellung: über das Datum statt über Millisekunden zählen
  if (step === DAY) return new Date(new Date(d).setDate(d.getDate() + 1));
  return new Date(d.getTime() + step);
}

/** Werte ({t: ISO, …}) → feste Achse in Ortszeit, leere Buckets mit 0. */
export function bucketize(hourly: { t: string; [k: string]: number | string }[], view: View, keys: string[]): Bucket[] {
  const step = stepOf(view);
  const span = isSpan(view) ? view.to.getTime() - view.from.getTime() : COUNT[view] * step;
  const starts: Date[] = [];
  if (isSpan(view)) {
    for (let d = floorLocal(view.from, step); d < view.to && starts.length < 1000; d = next(d, step)) starts.push(d);
  } else {
    const end = floorLocal(new Date(), step).getTime();
    for (let i = COUNT[view] - 1; i >= 0; i--)
      starts.push(view === '30d' ? new Date(new Date(end).setDate(new Date(end).getDate() - i)) : new Date(end - i * step));
  }
  const now = Date.now();
  const out: Bucket[] = starts.map((start) => {
    const end = next(start, step);
    return {
      start,
      end,
      label: axisLabel(start, step, span),
      title: bucketTitle(start, end, step),
      values: Object.fromEntries(keys.map((k) => [k, 0])),
      now: start.getTime() <= now && now < end.getTime() + MIN
    };
  });
  const index = new Map(out.map((b, i) => [b.start.getTime(), i]));
  for (const h of hourly) {
    const i = index.get(floorLocal(new Date(h.t), step).getTime());
    if (i === undefined) continue;
    for (const k of keys) out[i].values[k] += Number(h[k] ?? 0);
  }
  return out;
}

const hm = (d: Date) => `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;

function axisLabel(d: Date, step: number, span: number): string {
  if (step < 6 * HOUR) return span > DAY && d.getHours() === 0 && d.getMinutes() === 0 ? d.toLocaleDateString(locale, { weekday: 'short' }) : hm(d);
  if (step === 6 * HOUR) return d.toLocaleDateString(locale, { weekday: 'short' });
  return d.toLocaleDateString(locale, { day: '2-digit', month: '2-digit' });
}

function bucketTitle(d: Date, end: Date, step: number): string {
  if (step < 6 * HOUR) return `${d.toLocaleDateString(locale, { weekday: 'short' })} ${hm(d)}–${hm(end)}`;
  if (step === 6 * HOUR) return t('{0} {1}–{2} Uhr', d.toLocaleDateString(locale, { weekday: 'short', day: '2-digit', month: '2-digit' }), String(d.getHours()).padStart(2, '0'), String(d.getHours() + 6).padStart(2, '0'));
  return d.toLocaleDateString(locale, { weekday: 'long', day: '2-digit', month: '2-digit' });
}

/** Eigener Ausschnitt als Text, z. B. „Sa 19:00 – 21:00“ oder „Sa 12.12. 19:00 – So 13.12. 02:00“ */
export function spanLabel(s: Span): string {
  const day = (d: Date) => d.toLocaleDateString(locale, { weekday: 'short' });
  const date = (d: Date) => d.toLocaleDateString(locale, { day: '2-digit', month: '2-digit' });
  const sameDay = s.from.toDateString() === s.to.toDateString();
  const recent = Date.now() - s.from.getTime() < 6 * DAY;
  const left = recent ? `${day(s.from)} ${hm(s.from)}` : `${day(s.from)} ${date(s.from)} ${hm(s.from)}`;
  if (sameDay) return `${left} – ${hm(s.to)}`;
  return `${left} – ${recent ? day(s.to) : `${day(s.to)} ${date(s.to)}`} ${hm(s.to)}`;
}

/** Parameter für die Statistik-API */
export function viewQuery(view: View | 'all'): string {
  if (!isSpan(view)) return `range=${view}`;
  return `from=${encodeURIComponent(view.from.toISOString())}&to=${encodeURIComponent(view.to.toISOString())}`;
}

/** Link zu den Logs aus genau diesem Fenster (Klick auf einen Balken bzw. Punkt) */
export function logsHref(from: Date, to: Date, q = '', filter = ''): string {
  const p = new URLSearchParams({ from: from.toISOString(), to: to.toISOString() });
  if (q) p.set('q', q);
  if (filter) p.set('filter', filter);
  return `#/logs?${p.toString()}`;
}

export const fmt = (n: number) => n.toLocaleString(locale);

/** Kompakte Zahl für Achsen: 1.500 → 1,5 k */
export function compact(n: number): string {
  if (n >= 1e6) return `${(n / 1e6).toLocaleString(locale, { maximumFractionDigits: 1 })} M`;
  if (n >= 1e4) return `${(n / 1e3).toLocaleString(locale, { maximumFractionDigits: 0 })} k`;
  return fmt(n);
}

/** Saubere Achsenobergrenze (1, 2, 5 × 10^n) */
export function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 5, 10]) if (v <= m * p) return m * p;
  return 10 * p;
}

/** Wochentag (0 = Montag) × Stunde in Ortszeit */
export function weekGrid(hourly: { t: string; n: number }[]): number[][] {
  const grid = Array.from({ length: 7 }, () => Array(24).fill(0));
  for (const h of hourly) {
    const d = new Date(h.t);
    grid[(d.getDay() + 6) % 7][d.getHours()] += h.n;
  }
  return grid;
}

export const WEEKDAYS = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];

/** Farben aus dem Design (gegen die dunkle Fläche geprüft: Farbsehschwäche, Kontrast) */
export const SERIES = {
  mtls: { label: t('Ohne Zertifikat'), color: '#8B7CF6' },
  waf: { label: 'WAF', color: '#14A399' },
  ip: { label: t('IP-Filter'), color: '#CF7D45' },
  other: { label: t('Sonstige'), color: '#5E6573' }
} as const;
