// Wartungsmodus (#48): Hilfen für Dialog, Seiten-Editor und Anzeige
import type { Host, MaintenancePage } from './api';
import { locale, t } from './i18n';

export function defaultPage(): MaintenancePage {
  return {
    mode: 'simple',
    title: t('Wartungsarbeiten'),
    text: t('{{host}} wird gerade gewartet und ist bald wieder da.'),
    title_en: '',
    text_en: '',
    logo: '',
    color: '#4f7cff',
    theme: 'auto',
    countdown: true,
    reload: 60,
    status_link: true,
    html: '',
    files: [],
  };
}

/** Beispiel für den Experten-Modus */
export const HTML_EXAMPLE = `<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wartung</title>
<style>
  body { font-family: system-ui, sans-serif; display: grid; place-items: center; min-height: 100vh; margin: 0; }
</style>
</head>
<body>
  <main>
    <h1>{{host}} ist gleich zurück</h1>
    <p>{{grund}}</p>
    <p>Noch etwa {{countdown}}</p>
  </main>
</body>
</html>
`;

/** ISO (UTC) → Wert für <input type="datetime-local"> in der Zeitzone des Browsers */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

/** Wert aus <input type="datetime-local"> → ISO mit Zeitzone (oder null) */
export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export function formatWhen(iso: string | null | undefined): string {
  if (!iso) return '';
  return new Date(iso).toLocaleString(locale, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Uhrzeit, bei anderem Tag mit Datum (z. B. „00:45“ oder „12.12. 08:00“) */
export function formatTimeShort(iso: string | null | undefined): string {
  if (!iso) return '';
  const d = new Date(iso);
  const time = d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
  if (d.toDateString() === new Date().toDateString()) return time;
  return `${d.toLocaleDateString(locale, { day: '2-digit', month: '2-digit' })} ${time}`;
}

/** Datei → MIME-Typ und Base64 (ohne data:-Präfix) */
export function readFile(file: File): Promise<{ type: string; data: string }> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => {
      const url = String(r.result);
      const comma = url.indexOf(',');
      resolve({
        type: file.type || 'application/octet-stream',
        data: url.slice(comma + 1),
      });
    };
    r.onerror = () => reject(r.error ?? new Error(t('Datei nicht lesbar')));
    r.readAsDataURL(file);
  });
}

/** Dateiname für {{datei:…}}: nur Buchstaben, Ziffern, Punkt, - und _ */
export function safeName(name: string): string {
  const cleaned = name.replace(/[^A-Za-z0-9._-]+/g, '-').replace(/^[^A-Za-z0-9]+/, '');
  return cleaned.slice(0, 100) || 'datei';
}

/** Kurztext für Listen: „Wartung“, „Wartung geplant“ oder null */
export function maintenanceState(
  h: Host,
): { label: string; tone: 'warn' | 'neutral'; title: string } | null {
  const m = h.maintenance;
  if (h.maintenance_active) {
    const scope = m?.paths?.length ? t(' ({0})', m.paths.join(', ')) : '';
    return {
      label: t('Wartung'),
      tone: 'warn',
      title: m?.end
        ? t('Wartung{0} bis {1}', scope, formatWhen(m.end))
        : t('Wartung{0} bis zum Beenden', scope),
    };
  }
  if (h.monitor_window)
    return {
      label: t('Wartung bis {0}', formatTimeShort(h.monitor_window.until ?? h.monitor_window.end)),
      tone: 'neutral',
      title: t('Wartungsfenster des Monitors bis {0}{1} – keine Meldungen', formatWhen(h.monitor_window.until ?? h.monitor_window.end), h.monitor_window.note ? ` (${h.monitor_window.note})` : ''),
    };
  if (m?.start)
    return {
      label: t('Wartung geplant'),
      tone: 'neutral',
      title: t('Wartung ab {0}', formatWhen(m.start)),
    };
  return null;
}
