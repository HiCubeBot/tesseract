/**
 * Zeitraum in einem Diagramm aufziehen (#51), wie in Grafana.
 *
 * - Maus: mit gedrückter Taste ziehen → Auswahl; einfacher Klick → `onpick` (z. B. Logs).
 * - Touch: lang drücken (0,4 s) und ziehen, oder mit zwei Fingern den Bereich aufspannen.
 *   Tippen zeigt den Tooltip, nochmaliges Tippen auf denselben Wert → `onpick`.
 */

export interface BrushOptions {
  /** Bucket-Index unter dem Zeiger (gerundet und begrenzt) */
  index: (e: PointerEvent) => number;
  onselect?: (a: number, b: number) => void;
  onpick?: (i: number) => void;
  /** Touch: Tooltip zeigen/umschalten */
  ontap?: (i: number) => void;
}

const LONG_PRESS = 400;
const MOVE_TOLERANCE = 8;

export class Brush {
  a = $state<number | null>(null);
  b = $state<number | null>(null);

  private opts: BrushOptions;
  private mode: 'none' | 'mouse' | 'pending' | 'long' | 'two' = 'none';
  private touches = new Map<number, number>();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private startX = 0;
  private startY = 0;
  private moved = false;

  constructor(opts: BrushOptions) {
    this.opts = opts;
  }

  get active(): boolean {
    return this.mode === 'mouse' || this.mode === 'long' || this.mode === 'two';
  }

  /** Auswahl als [von, bis] (Indizes, aufsteigend) oder null */
  get range(): [number, number] | null {
    if (this.a === null || this.b === null) return null;
    return this.a <= this.b ? [this.a, this.b] : [this.b, this.a];
  }

  private clearTimer() {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }

  private reset() {
    this.clearTimer();
    this.mode = 'none';
    this.a = this.b = null;
    this.moved = false;
  }

  private commit() {
    const r = this.range;
    const wasMoved = this.moved;
    this.reset();
    if (!r) return;
    if (r[1] > r[0]) this.opts.onselect?.(r[0], r[1]);
    else if (!wasMoved) this.opts.onpick?.(r[0]);
  }

  down = (e: PointerEvent) => {
    const i = this.opts.index(e);
    if (e.pointerType === 'mouse') {
      if (e.button !== 0 || (!this.opts.onselect && !this.opts.onpick)) return;
      (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
      this.mode = 'mouse';
      this.a = this.b = i;
      this.moved = false;
      e.preventDefault();
      return;
    }
    // Touch/Stift
    this.touches.set(e.pointerId, i);
    if (this.touches.size === 2 && this.opts.onselect) {
      this.clearTimer();
      const [x, y] = [...this.touches.values()];
      this.mode = 'two';
      this.a = x;
      this.b = y;
      this.moved = true;
      e.preventDefault();
      return;
    }
    if (this.touches.size > 1) return;
    this.mode = 'pending';
    this.startX = e.clientX;
    this.startY = e.clientY;
    this.a = null;
    this.b = null;
    this.clearTimer();
    if (this.opts.onselect)
      this.timer = setTimeout(() => {
        if (this.mode !== 'pending') return;
        this.mode = 'long';
        this.a = this.b = i;
        this.moved = false;
        navigator.vibrate?.(10);
      }, LONG_PRESS);
  };

  move = (e: PointerEvent) => {
    const i = this.opts.index(e);
    if (this.mode === 'mouse' || this.mode === 'long') {
      if (i !== this.b) this.moved = true;
      this.b = i;
      if (this.mode === 'long') e.preventDefault();
      return;
    }
    if (this.mode === 'two' && this.touches.has(e.pointerId)) {
      this.touches.set(e.pointerId, i);
      const [x, y] = [...this.touches.values()];
      this.a = x;
      this.b = y;
      e.preventDefault();
      return;
    }
    if (this.mode === 'pending') {
      // Bewegung vor dem langen Druck = Scrollen, keine Auswahl
      if (Math.abs(e.clientX - this.startX) > MOVE_TOLERANCE || Math.abs(e.clientY - this.startY) > MOVE_TOLERANCE) {
        this.clearTimer();
        this.mode = 'none';
      }
    }
  };

  up = (e: PointerEvent) => {
    if (e.pointerType !== 'mouse') {
      const wasPending = this.mode === 'pending';
      const i = this.touches.get(e.pointerId);
      this.touches.delete(e.pointerId);
      if (wasPending) {
        this.reset();
        if (i !== undefined) this.opts.ontap?.(i);
        return;
      }
      if (this.mode === 'two' || this.mode === 'long') this.commit();
      return;
    }
    if (this.mode === 'mouse') this.commit();
  };

  cancel = (e: PointerEvent) => {
    this.touches.delete(e.pointerId);
    this.reset();
  };
}
