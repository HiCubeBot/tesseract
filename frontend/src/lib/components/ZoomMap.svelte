<script lang="ts">
  import { t } from '../i18n';
  /**
   * Zoombare Herkunftskarte: Mausrad/Pinch bzw. Knöpfe zum Zoomen, Ziehen zum Verschieben.
   * Punkte: Städte (mit Stadt-Datenbank) oder Länder. Nahe Punkte werden je nach Zoom zu einem
   * Kreis zusammengefasst („Karlsruhe +35“). Kartendaten aus dem eigenen Build (Natural Earth):
   * zuerst die groben 110m-Grenzen, ab Zoom 3 die genaueren 50m-Grenzen (kleine Länder wie
   * Luxemburg, Malta, Singapur). Optional Länder nach Anzahl eingefärbt (logarithmisch, mit
   * Legende) und je Punkt der Anteil der Abgelehnten als roter Ring. Bedienung auch per Tastatur
   * (Pfeile, +/−, 0) und im Vollbild.
   */
  import { geoArea, geoNaturalEarth1, geoPath } from 'd3-geo';
  import { feature } from 'topojson-client';
  import type { Feature, FeatureCollection, Geometry, MultiPolygon, Polygon } from 'geojson';
  import { NAME_TO_ALPHA2, NUMERIC_TO_ALPHA2 } from '../geo';
  import { countryName } from '../api';
  import { fmt } from '../stats';

  interface Point {
    key: string;
    label: string;
    country: string;
    count: number;
    lat?: number;
    lon?: number;
    /** davon abgelehnt – zeigt den Anteil als roten Ring */
    denied?: number;
  }

  interface Props {
    points: Point[];
    label: string;
    color?: string;
    /** Wort für den Tooltip, z. B. „Anfragen“ */
    unit?: string;
    /** ausgewähltes Land (ISO-Code) – wird hervorgehoben und herangezoomt */
    selected?: string | null;
    /** Klick auf ein Land (bzw. ins Meer: null) */
    onSelect?: (code: string | null) => void;
    /** Klick auf einen Punkt (Stadt bzw. Land) */
    onPoint?: (p: Point) => void;
    /** Kreise anzeigen */
    bubbles?: boolean;
    /** Länder nach Anzahl einfärben (ISO-Code → Anzahl) */
    shade?: Map<string, number> | null;
    /** Anteil der Abgelehnten als Ring zeigen */
    ring?: boolean;
  }

  let {
    points,
    label,
    color = '#8B7CF6',
    unit = 'Anfragen',
    selected = null,
    onSelect,
    onPoint,
    bubbles = true,
    shade = null,
    ring = false
  }: Props = $props();

  type Country = Feature<Geometry, { name: string }> & { code: string };
  // grobe Grenzen (Projektion wird daran ausgerichtet) und – ab Zoom 3 nachgeladen – genaue
  let coarse110 = $state<Country[]>([]);
  let fine50 = $state<Country[] | null>(null);
  let width = $state(0);
  let fullscreen = $state(false);
  let frameEl = $state<HTMLDivElement | null>(null);

  function toCountries(m: { default: unknown }): Country[] {
    const topo = m.default as Parameters<typeof feature>[0] & { objects: { countries: never } };
    const fc = feature(topo, topo.objects.countries) as unknown as FeatureCollection<Geometry, { name: string }>;
    return fc.features
      .map((f) => ({ ...f, code: NUMERIC_TO_ALPHA2[String(f.id)] ?? NAME_TO_ALPHA2[f.properties.name] ?? '' }))
      .filter((f) => f.code !== 'AQ');
  }

  import('world-atlas/countries-110m.json').then((m) => (coarse110 = toCountries(m)));
  let loadingFine = false;
  function loadFine() {
    if (fine50 || loadingFine) return;
    loadingFine = true;
    import('world-atlas/countries-50m.json').then((m) => (fine50 = toCountries(m))).catch(() => (loadingFine = false));
  }

  const W = $derived(Math.max(300, width || 800));
  // im Vollbild die ganze Höhe nutzen
  let screenH = $state(typeof window !== 'undefined' ? window.innerHeight : 800);
  const H = $derived(fullscreen ? Math.max(300, screenH - 60) : Math.round(W * 0.52));
  const projection = $derived(
    coarse110.length
      ? geoNaturalEarth1().fitSize([W, H], { type: 'FeatureCollection', features: coarse110 } as FeatureCollection)
      : null
  );
  const path = $derived(projection ? geoPath(projection) : null);
  const byCode = $derived(new Map(coarse110.map((c) => [c.code, c])));

  // Ansicht: Zoomfaktor k und Verschiebung (tx, ty) in SVG-Koordinaten
  let k = $state(1);
  let tx = $state(0);
  let ty = $state(0);
  const MAX_K = 40;
  const countries = $derived(k >= 3 && fine50 ? fine50 : coarse110);
  $effect(() => {
    if (k >= 2.5) loadFine();
  });

  function clampView() {
    tx = Math.min(0, Math.max(W - W * k, tx));
    ty = Math.min(0, Math.max(H - H * k, ty));
  }

  function zoomAt(factor: number, cx: number, cy: number) {
    const nk = Math.max(1, Math.min(MAX_K, k * factor));
    const f = nk / k;
    tx = cx - (cx - tx) * f;
    ty = cy - (cy - ty) * f;
    k = nk;
    clampView();
  }

  function svgPoint(e: { clientX: number; clientY: number }, el: Element): [number, number] {
    const r = el.getBoundingClientRect();
    return [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H];
  }

  function onWheel(e: WheelEvent) {
    e.preventDefault();
    const [x, y] = svgPoint(e, e.currentTarget as Element);
    // stufenlos: ein Rastschritt (≈100) ≈ Faktor 1,2; Trackpads liefern kleine Werte
    const dy = e.deltaMode === 1 ? e.deltaY * 33 : e.deltaY;
    zoomAt(Math.exp(-Math.max(-300, Math.min(300, dy)) * 0.0018), x, y);
  }

  // Mausrad nicht passiv anmelden – sonst scrollt die Seite statt zu zoomen
  let svgEl = $state<SVGSVGElement | null>(null);
  $effect(() => {
    const el = svgEl;
    if (!el) return;
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  });

  // Touchscreen ohne Maus: Hinweis passend zu Fingern statt Mausrad
  const coarse = typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches;

  // Ziehen und Pinch-Zoom mit Pointer-Events
  const pointers = new Map<number, [number, number]>();
  let pinchDist = 0;
  // Klick statt Ziehen: kaum bewegt zwischen Drücken und Loslassen
  let downAt: [number, number] | null = null;
  let moved = 0;
  let grabbing = $state(false);

  function onDown(e: PointerEvent) {
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, svgPoint(e, e.currentTarget as Element));
    grabbing = true;
    downAt = pointers.size === 1 ? [e.clientX, e.clientY] : null;
    moved = 0;
    if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      pinchDist = Math.hypot(a[0] - b[0], a[1] - b[1]);
    }
  }

  function onMove(e: PointerEvent) {
    if (!pointers.has(e.pointerId)) return;
    const p = svgPoint(e, e.currentTarget as Element);
    const prev = pointers.get(e.pointerId)!;
    pointers.set(e.pointerId, p);
    if (pointers.size === 1) {
      const dx = p[0] - prev[0];
      const dy = p[1] - prev[1];
      moved += Math.abs(dx) + Math.abs(dy);
      tx += dx;
      ty += dy;
      clampView();
    } else if (pointers.size === 2) {
      const [a, b] = [...pointers.values()];
      const d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (pinchDist) zoomAt(d / pinchDist, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      pinchDist = d;
    }
  }

  function onUp(e: PointerEvent) {
    const wasClick = downAt !== null && pointers.size === 1 && moved < 4 && e.type === 'pointerup';
    pointers.delete(e.pointerId);
    downAt = null;
    if (wasClick && onSelect) {
      // Wegen Pointer-Capture kommt der Klick am SVG an – Land unter dem Zeiger suchen
      const hits = document.elementsFromPoint(e.clientX, e.clientY);
      const dot = hits.find((x) => x instanceof SVGCircleElement && (x as SVGElement).dataset.key) as SVGElement | undefined;
      const hit = dot ? clusters.find((c) => c.lead.key === dot.dataset.key) : undefined;
      if (hit && onPoint) onPoint(hit.lead);
      else {
        const el = hits.find((x) => x instanceof SVGPathElement && x.dataset.code);
        const code = (el as SVGPathElement | undefined)?.dataset.code ?? (hit ? hit.lead.country : null);
        onSelect(code && code === selected ? null : code);
      }
    } else if (wasClick && onPoint) {
      const dot = document.elementsFromPoint(e.clientX, e.clientY).find((x) => x instanceof SVGCircleElement && (x as SVGElement).dataset.key) as
        | SVGElement
        | undefined;
      const hit = dot ? clusters.find((c) => c.lead.key === dot.dataset.key) : undefined;
      if (hit) onPoint(hit.lead);
    }
    if (pointers.size < 2) pinchDist = 0;
    if (pointers.size === 0) grabbing = false;
  }

  function reset() {
    k = 1;
    tx = 0;
    ty = 0;
  }

  /** Tastatur: Pfeile verschieben, +/− zoomen, 0 = ganze Welt, Esc hebt die Auswahl auf */
  function onKey(e: KeyboardEvent) {
    const step = 40;
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [step, 0],
      ArrowRight: [-step, 0],
      ArrowUp: [0, step],
      ArrowDown: [0, -step]
    };
    if (moves[e.key]) {
      tx += moves[e.key][0];
      ty += moves[e.key][1];
      clampView();
    } else if (e.key === '+' || e.key === '=') zoomAt(1.6, W / 2, H / 2);
    else if (e.key === '-' || e.key === '_') zoomAt(1 / 1.6, W / 2, H / 2);
    else if (e.key === '0') reset();
    else if (e.key === 'Escape' && selected && onSelect) onSelect(null);
    else return;
    e.preventDefault();
  }

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await frameEl?.requestFullscreen();
    } catch {
      // Vollbild nicht erlaubt (z. B. iPhone) – Karte bleibt, wie sie ist
    }
  }
  function onFullscreenChange() {
    fullscreen = !!document.fullscreenElement && document.fullscreenElement === frameEl;
    screenH = window.innerHeight;
    reset();
  }
  const canFullscreen = typeof document !== 'undefined' && !!document.fullscreenEnabled;

  /** An ein Land heranzoomen (größtes Teilstück, damit Frankreich nicht in der Karibik endet) */
  function zoomTo(code: string) {
    const f = byCode.get(code);
    if (!f || !path) return;
    let g: Geometry = f.geometry;
    if (g.type === 'MultiPolygon') {
      const parts = (g as MultiPolygon).coordinates.map((c) => ({ type: 'Polygon', coordinates: c }) as Polygon);
      g = parts.reduce((a, b) => (geoArea(b) > geoArea(a) ? b : a));
    }
    const [[x0, y0], [x1, y1]] = path.bounds(g as never);
    const nk = Math.max(1, Math.min(MAX_K, 0.7 / Math.max((x1 - x0) / W, (y1 - y0) / H, 0.001)));
    k = nk;
    tx = W / 2 - nk * ((x0 + x1) / 2);
    ty = H / 2 - nk * ((y0 + y1) / 2);
    clampView();
  }

  // Auswahl von außen (Klick auf der Karte oder in der Liste): heranzoomen
  let zoomedFor: string | null = null;
  $effect(() => {
    const code = selected;
    if (!path || code === zoomedFor) return;
    zoomedFor = code;
    if (code) zoomTo(code);
    else reset();
  });

  /** Mittelpunkt des größten Teilstücks eines Landes */
  function anchor(f: Country): [number, number] | null {
    if (!path) return null;
    let g: Geometry = f.geometry;
    if (g.type === 'MultiPolygon') {
      const parts = (g as MultiPolygon).coordinates.map((c) => ({ type: 'Polygon', coordinates: c }) as Polygon);
      g = parts.reduce((a, b) => (geoArea(b) > geoArea(a) ? b : a));
    }
    const c = path.centroid(g as never);
    return Number.isFinite(c[0]) ? c : null;
  }

  // Punkte in Kartenkoordinaten (ohne Zoom)
  const placed = $derived.by(() => {
    if (!projection) return [];
    const out: (Point & { x: number; y: number })[] = [];
    for (const p of points) {
      let xy: [number, number] | null = null;
      if (p.lat != null && p.lon != null) xy = projection([p.lon, p.lat]) as [number, number] | null;
      else {
        const f = byCode.get(p.country);
        xy = f ? anchor(f) : null;
      }
      if (xy && Number.isFinite(xy[0])) out.push({ ...p, x: xy[0], y: xy[1] });
    }
    return out;
  });

  // Zusammenfassen: Punkte, die bei aktuellem Zoom näher als 22 px liegen
  const clusters = $derived.by(() => {
    const sorted = [...placed].sort((a, b) => b.count - a.count);
    const out: { x: number; y: number; count: number; lead: (typeof sorted)[number]; members: number }[] = [];
    const R = 22 / k;
    for (const p of sorted) {
      const c = out.find((o) => Math.hypot(o.lead.x - p.x, o.lead.y - p.y) < R);
      if (c) {
        c.count += p.count;
        c.members += 1;
      } else out.push({ x: p.x, y: p.y, count: p.count, lead: p, members: 1 });
    }
    return out;
  });
  const max = $derived(Math.max(1, ...clusters.map((c) => c.count)));
  // Anteil der Abgelehnten je Kreis (Summe über die zusammengefassten Punkte)
  const deniedOf = $derived.by(() => {
    const out = new Map<string, number>();
    if (!ring) return out;
    const R = 22 / k;
    const sorted = [...placed].sort((a, b) => b.count - a.count);
    for (const p of sorted) {
      const c = clusters.find((o) => Math.hypot(o.lead.x - p.x, o.lead.y - p.y) < R);
      if (c) out.set(c.lead.key, (out.get(c.lead.key) ?? 0) + (p.denied ?? 0));
    }
    return out;
  });

  // Einfärbung: logarithmisch zwischen 1 und dem größten Wert
  const shadeMax = $derived(shade ? Math.max(1, ...shade.values()) : 1);
  function shadeLevel(n: number | undefined): number {
    if (!n) return 0;
    return Math.log1p(n) / Math.log1p(shadeMax);
  }
  /** Anteil der Farbe für die Einfärbung (CSS-Variable --p), undefined = nicht eingefärbt */
  function shadePct(n: number | undefined): string | undefined {
    if (!shade || !n) return undefined;
    return Math.round(14 + 76 * shadeLevel(n)) + '%';
  }
  const legendSteps = $derived.by(() => {
    if (!shade || shadeMax <= 1) return [1];
    const out = [1];
    for (let v = 10; v < shadeMax; v *= 10) out.push(v);
    out.push(shadeMax);
    return out;
  });
  const radius = (n: number) => Math.max(3, Math.sqrt(n / max) * Math.min(28, W / 30));
  const labelled = $derived(new Set(clusters.slice(0, 8).map((c) => c.lead.key)));
  const active = $derived(new Set(points.map((p) => p.country)));

  let hover = $state<(typeof clusters)[number] | null>(null);
  let hoverCountry = $state<string | null>(null);
  const sx = (x: number) => x * k + tx;
  const sy = (y: number) => y * k + ty;
</script>

<svelte:document onfullscreenchange={onFullscreenChange} />

<figure class="map" bind:clientWidth={width}>
  {#if path}
    <div class="frame" class:full={fullscreen} class:narrow={W < 560} bind:this={frameEl} style:--map-color={color}>
      <!-- Karte als Anwendung: per Tastatur bedienbar (Pfeile, +/−, 0, Esc) -->
      <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
      <svg
        tabindex="0"
        onkeydown={onKey}
        width={W}
        height={H}
        viewBox="0 0 {W} {H}"
        role="application"
        aria-label={label}
        aria-roledescription={t('Karte')}
        class:grabbing
        bind:this={svgEl}
        onpointerdown={onDown}
        onpointermove={onMove}
        onpointerup={onUp}
        onpointercancel={onUp}
        ondblclick={(e) => {
          const [x, y] = svgPoint(e, e.currentTarget as Element);
          zoomAt(2, x, y);
        }}
      >
        <g transform="translate({tx} {ty}) scale({k})">
          {#each countries as c (c.id ?? c.properties.name)}
            <path
              d={path(c) ?? ''}
              data-code={c.code || undefined}
              class="land"
              class:active={active.has(c.code)}
              class:selected={selected === c.code}
              class:clickable={!!onSelect && !!c.code}
              class:shaded={selected !== c.code && !!shadePct(shade?.get(c.code))}
              style:--p={shadePct(shade?.get(c.code))}
              style:stroke-width={(selected === c.code ? 1.6 : 0.6) / k}
              role="presentation"
              onpointerenter={() => (hoverCountry = shade && c.code ? c.code : null)}
              onpointerleave={() => (hoverCountry = null)}
            />
          {/each}
        </g>
        {#if bubbles}
          {#each clusters as c (c.lead.key)}
            {@const r = radius(c.count)}
            {@const share = ring ? Math.min(1, (deniedOf.get(c.lead.key) ?? 0) / Math.max(1, c.count)) : 0}
            <circle
              cx={sx(c.x)}
              cy={sy(c.y)}
              {r}
              fill={color}
              data-key={c.lead.key}
              class="bubble"
              class:clickable={!!onPoint || !!onSelect}
              class:dim={hover !== null && hover !== c}
              role="presentation"
              onpointerenter={() => (hover = c)}
              onpointerleave={() => (hover = null)}
            />
            {#if share > 0}
              <!-- Anteil der Abgelehnten: roter Ring im Uhrzeigersinn ab 12 Uhr -->
              <circle
                cx={sx(c.x)}
                cy={sy(c.y)}
                r={r + 1.5}
                class="ring"
                pathLength="100"
                stroke-dasharray="{share * 100} 100"
                transform="rotate(-90 {sx(c.x)} {sy(c.y)})"
              />
            {/if}
          {/each}
        {/if}
        {#each bubbles ? clusters : [] as c (c.lead.key)}
          {#if labelled.has(c.lead.key)}
            {@const r = radius(c.count)}
            <text x={sx(c.x) + r + 4} y={sy(c.y) + 4} class="lbl">
              {c.lead.label}{c.members > 1 ? ` +${c.members - 1}` : ''} <tspan class="n">{fmt(c.count)}</tspan>
            </text>
          {/if}
        {/each}
      </svg>
      <div class="zoom" role="group" aria-label={t('Zoom')}>
        <button type="button" aria-label={t('Hineinzoomen')} onclick={() => zoomAt(1.6, W / 2, H / 2)}>+</button>
        <button type="button" aria-label={t('Herauszoomen')} onclick={() => zoomAt(1 / 1.6, W / 2, H / 2)}>−</button>
        <button type="button" aria-label={t('Ganze Welt')} title={t('Ganze Welt')} onclick={reset} disabled={k === 1}>⌂</button>
        {#if canFullscreen}
          <button
            type="button"
            aria-label={fullscreen ? t('Vollbild beenden') : t('Vollbild')}
            title={fullscreen ? t('Vollbild beenden') : t('Vollbild')}
            aria-pressed={fullscreen}
            onclick={toggleFullscreen}>{fullscreen ? '⤡' : '⤢'}</button
          >
        {/if}
      </div>
      {#if shade && shade.size}
        <div class="legend" aria-hidden="true">
          <span class="legend-title">{unit}</span>
          <span class="legend-bar"></span>
          <span class="legend-ticks">
            {#each legendSteps as v (v)}<span>{fmt(v)}</span>{/each}
          </span>
        </div>
      {/if}
      {#if hover}
        <div class="tip" style:left="{(sx(hover.x) / W) * 100}%" style:top="{(sy(hover.y) / H) * 100}%">
          <strong>{hover.lead.label}{hover.members > 1 ? t(' und {0} weitere', hover.members - 1) : ''}</strong>
          {#if hover.lead.label !== countryName(hover.lead.country)}<span class="muted">{countryName(hover.lead.country)}</span>{/if}
          <span>{fmt(hover.count)} {unit}</span>
          {#if ring && (deniedOf.get(hover.lead.key) ?? 0) > 0}
            <span class="bad">{t('{0} abgelehnt', fmt(deniedOf.get(hover.lead.key) ?? 0))}</span>
          {/if}
        </div>
      {:else if hoverCountry && shade}
        <div class="tip corner">
          <strong>{countryName(hoverCountry)}</strong>
          <span>{fmt(shade.get(hoverCountry) ?? 0)} {unit}</span>
        </div>
      {/if}
    </div>
  {:else}
    <div class="loading" style:height="{H}px">{t('Karte wird geladen …')}</div>
  {/if}
  <figcaption class="muted">
    {#if coarse}
      {t('Kreisfläche = Anzahl · mit zwei Fingern oder +/− zoomen, seitlich wischen zum Verschieben{0}', onSelect ? t(' · Land antippen für Details') : '')}
    {:else}
      {t('Kreisfläche = Anzahl · Mausrad, Doppelklick oder +/− zum Zoomen, Ziehen zum Verschieben{0}', onSelect ? t(' · Land anklicken für Details') : '')}
      {t('· Tastatur: Pfeile, +/−, 0')}
    {/if}
    {#if ring}{t('· roter Ring = Anteil abgelehnt')}{/if}
  </figcaption>
</figure>

<style>
  .map {
    margin: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .frame {
    position: relative;
    border-radius: var(--radius);
    overflow: hidden;
    background: var(--bg);
    border: 1px solid var(--border);
  }
  svg {
    display: block;
    width: 100%;
    height: auto;
    cursor: grab;
    /* Touch: senkrecht wischen scrollt die Seite, waagerecht verschiebt, zwei Finger zoomen */
    touch-action: pan-y;
    user-select: none;
  }
  svg.grabbing {
    cursor: grabbing;
  }
  .frame.full {
    display: flex;
    align-items: center;
    justify-content: center;
    background: var(--bg);
  }
  svg:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -2px;
  }
  .land {
    fill: var(--map-land);
    stroke: var(--surface);
  }
  .land.shaded {
    fill: color-mix(in srgb, var(--map-color) var(--p), var(--map-land));
  }
  .land.active {
    fill: color-mix(in srgb, var(--accent) 16%, var(--surface-raised));
  }
  .land.clickable {
    cursor: pointer;
  }
  .land.clickable:hover {
    fill: color-mix(in srgb, var(--accent) 26%, var(--surface-raised));
  }
  .land.selected {
    fill: color-mix(in srgb, var(--accent) 34%, var(--surface-raised));
    stroke: var(--accent);
  }
  .bubble {
    fill-opacity: 0.55;
    stroke: var(--surface);
    stroke-width: 1;
    transition: fill-opacity 0.15s;
  }
  .bubble.dim {
    fill-opacity: 0.25;
  }
  .bubble.clickable {
    cursor: pointer;
  }
  .ring {
    fill: none;
    stroke: #e5484d;
    stroke-width: 3;
    pointer-events: none;
  }
  .legend {
    position: absolute;
    left: 10px;
    bottom: 10px;
    display: flex;
    flex-direction: column;
    gap: 3px;
    padding: 6px 8px;
    border-radius: var(--radius);
    background: color-mix(in srgb, var(--surface) 88%, transparent);
    border: 1px solid var(--border);
    font-size: 11px;
    pointer-events: none;
  }
  .legend-title {
    color: var(--text-muted);
  }
  .legend-bar {
    display: block;
    width: 140px;
    height: 8px;
    border-radius: 2px;
    background: linear-gradient(to right, color-mix(in srgb, var(--map-color) 14%, var(--map-land)), var(--map-color));
  }
  .legend-ticks {
    display: flex;
    justify-content: space-between;
    width: 140px;
    font-variant-numeric: tabular-nums;
  }
  /* kleine Karte (Handy): Knöpfe in einer Reihe, Legende kompakt */
  .narrow .zoom {
    flex-direction: row;
    right: 6px;
    top: 6px;
  }
  .narrow .zoom button {
    width: 28px;
    height: 28px;
    font-size: 14px;
  }
  .narrow .legend {
    left: 6px;
    bottom: 6px;
    padding: 3px 5px;
    font-size: 9px;
  }
  .narrow .legend-title {
    display: none;
  }
  .narrow .legend-bar,
  .narrow .legend-ticks {
    width: 84px;
  }
  .narrow .legend-bar {
    height: 5px;
  }
  .tip.corner {
    left: auto;
    right: 50px;
    top: 10px;
    transform: none;
  }
  .tip .bad {
    color: var(--bad-text, #e5484d);
  }
  .lbl {
    font-size: 11px;
    fill: var(--text);
    paint-order: stroke;
    stroke: var(--surface);
    stroke-width: 3px;
    pointer-events: none;
  }
  .lbl .n {
    fill: var(--text-muted);
  }
  .zoom {
    position: absolute;
    right: 10px;
    top: 10px;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .zoom button {
    width: 30px;
    height: 30px;
    border-radius: var(--radius);
    border: 1px solid var(--border-input);
    background: var(--surface);
    color: var(--text);
    font-size: 16px;
    line-height: 1;
    cursor: pointer;
  }
  .zoom button:focus-visible {
    outline: 2px solid var(--accent);
  }
  .zoom button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .tip {
    position: absolute;
    transform: translate(-50%, calc(-100% - 12px));
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 8px 10px;
    border-radius: var(--radius);
    background: var(--surface-raised);
    border: 1px solid var(--border);
    font-size: 12px;
    white-space: nowrap;
    pointer-events: none;
  }
  .loading {
    display: flex;
    align-items: center;
    justify-content: center;
    color: var(--text-muted);
  }
  figcaption {
    font-size: 11px;
  }
</style>
