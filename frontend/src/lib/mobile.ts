/**
 * Tabellen auf dem Handy als Karten: Jede Zelle bekommt die Spaltenüberschrift als
 * `data-label`, die app.css auf schmalen Bildschirmen vor den Wert schreibt.
 * Gilt für alle `.table` außer `.matrix` (Kreuztabellen scrollen in ihrem Rahmen).
 */
function label(root: HTMLElement) {
  for (const table of root.querySelectorAll<HTMLTableElement>('table.table:not(.matrix)')) {
    const heads: string[] = [];
    const row = table.tHead?.rows[0];
    if (!row) continue;
    for (const th of Array.from(row.cells)) {
      const text = (th.textContent ?? '').trim();
      for (let i = 0; i < th.colSpan; i++) heads.push(text);
    }
    for (const body of Array.from(table.tBodies)) {
      for (const tr of Array.from(body.rows)) {
        let col = 0;
        for (const td of Array.from(tr.cells)) {
          const text = td.colSpan > 1 && tr.cells.length === 1 ? '' : (heads[col] ?? '');
          if (td.dataset.label !== text) td.dataset.label = text;
          col += td.colSpan;
        }
      }
    }
  }
}

export function labelTables(node: HTMLElement) {
  // Der Beobachter sammelt Änderungen ohnehin gebündelt; data-label selbst beobachtet er nicht
  const observer = new MutationObserver(() => label(node));
  observer.observe(node, { childList: true, subtree: true, characterData: true });
  label(node);
  return { destroy: () => observer.disconnect() };
}

/** Reiterleisten, die auf dem Handy seitlich scrollen: den aktiven Reiter sichtbar machen. */
export function showCurrentTab(node: HTMLElement) {
  const current = node.querySelector<HTMLElement>('[aria-current="page"]');
  if (current && node.scrollWidth > node.clientWidth) {
    node.scrollLeft = current.offsetLeft - (node.clientWidth - current.offsetWidth) / 2;
  }
}
