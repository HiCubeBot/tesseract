/**
 * Zeitraum einer Statistik-Seite (#51): fester Bereich (24 h, 7 Tage, 30 Tage …) oder ein
 * eigener Ausschnitt, der per Ziehen im Diagramm entsteht. Steht in der URL
 * (`#/stats/traffic?from=…&to=…` bzw. `?range=7d`), damit man ihn teilen kann.
 */
import { isSpan, type Span } from './stats';

export type Preset = string;
export type TimeValue = Preset | Span;

const MIN_SPAN = 5 * 60e3;
const DAY = 24 * 3600e3;

function params(): URLSearchParams {
  return new URLSearchParams(location.hash.split('?')[1] ?? '');
}

function parse(presets: readonly Preset[], fallback: Preset): TimeValue {
  const p = params();
  const from = p.get('from');
  const to = p.get('to');
  if (from && to) {
    const f = new Date(from);
    const tt = new Date(to);
    if (!Number.isNaN(f.getTime()) && !Number.isNaN(tt.getTime()) && tt.getTime() - f.getTime() >= MIN_SPAN) return { from: f, to: tt };
  }
  const r = p.get('range');
  return r && presets.includes(r) ? r : fallback;
}

export class TimeView {
  readonly presets: readonly Preset[];
  readonly fallback: Preset;
  value = $state<TimeValue>('24h');
  /** frühere Auswahlen für „Zurück“ */
  stack = $state<TimeValue[]>([]);

  constructor(presets: readonly Preset[], fallback: Preset = presets[0]) {
    this.presets = presets;
    this.fallback = fallback;
    this.value = parse(presets, fallback);
  }

  get custom(): boolean {
    return isSpan(this.value);
  }

  /** Index des festen Bereichs (−1 bei eigenem Ausschnitt) */
  get presetIndex(): number {
    return isSpan(this.value) ? -1 : this.presets.indexOf(this.value);
  }

  set(v: TimeValue) {
    this.stack = [...this.stack.slice(-19), this.value];
    this.value = v;
    this.write();
  }

  select(from: Date, to: Date) {
    const now = Date.now();
    const t = Math.min(to.getTime(), now);
    let f = from.getTime();
    if (t - f < MIN_SPAN) f = t - MIN_SPAN;
    this.set({ from: new Date(f), to: new Date(t) });
  }

  back() {
    const prev = this.stack.at(-1);
    if (prev === undefined) return;
    this.stack = this.stack.slice(0, -1);
    this.value = prev;
    this.write();
  }

  /** Ausschnitt verdoppeln (um die Mitte, nicht über jetzt hinaus); feste Bereiche: nächstgrößer */
  zoomOut() {
    const v = this.value;
    if (!isSpan(v)) {
      const i = this.presets.indexOf(v);
      const nextPreset = this.presets.slice(i + 1).find((p) => p !== 'all');
      if (nextPreset) this.set(nextPreset);
      return;
    }
    const span = v.to.getTime() - v.from.getTime();
    const largest = this.presets.filter((p) => p !== 'all').at(-1) ?? '30d';
    if (span * 2 >= 30 * DAY) {
      this.set(largest);
      return;
    }
    const now = Date.now();
    let to = v.to.getTime() + span / 2;
    let from = v.from.getTime() - span / 2;
    if (to > now) {
      from -= to - now;
      to = now;
    }
    this.set({ from: new Date(from), to: new Date(to) });
  }

  get canZoomOut(): boolean {
    const v = this.value;
    if (isSpan(v)) return true;
    const i = this.presets.indexOf(v);
    return this.presets.slice(i + 1).some((p) => p !== 'all');
  }

  /** In die URL schreiben (ohne neuen Verlaufseintrag) */
  private write() {
    const [path, query = ''] = location.hash.split('?');
    const p = new URLSearchParams(query);
    p.delete('from');
    p.delete('to');
    p.delete('range');
    const v = this.value;
    if (isSpan(v)) {
      p.set('from', v.from.toISOString());
      p.set('to', v.to.toISOString());
    } else if (v !== this.fallback) {
      p.set('range', v);
    }
    const qs = p.toString();
    history.replaceState(history.state, '', `${location.pathname}${location.search}${path}${qs ? `?${qs}` : ''}`);
  }
}
