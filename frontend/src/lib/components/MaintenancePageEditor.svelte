<script lang="ts">
  import { t } from '../i18n';
  // Wartungsseite bearbeiten: einfach (Titel, Markdown, Logo, Farben …) oder als Experte
  // eigenes HTML/CSS mit Dateien – mit Vorschau. Für Vorlagen (Einstellungen) und eigene Seiten.
  import SegmentedControl from './SegmentedControl.svelte';
  import Toggle from './Toggle.svelte';
  import Button from './Button.svelte';
  import { api, type MaintenancePage, type MaintenancePreview } from '../api';
  import { HTML_EXAMPLE, readFile, safeName } from '../maintenance';
  import { toasts } from '../toast.svelte';

  interface Props {
    page: MaintenancePage;
    /** Domain für Platzhalter in der Vorschau */
    domain?: string;
    /** voraussichtliches Ende und Grund für die Vorschau */
    end?: string | null;
    reason?: string;
    contact?: string;
  }

  let { page = $bindable(), domain = 'dienst.beispiel.de', end = null, reason = '', contact = '' }: Props = $props();
  const id = $props.id();

  let mode = $state(page.mode === 'html' ? 1 : 0);
  $effect(() => {
    page.mode = mode === 1 ? 'html' : 'simple';
    if (page.mode === 'html' && !page.html.trim()) page.html = HTML_EXAMPLE;
  });

  // ---------- Vorschau ----------
  let preview = $state<MaintenancePreview | null>(null);
  let previewError = $state('');
  let lang = $state<'de' | 'en'>('de');
  let timer: ReturnType<typeof setTimeout> | undefined;

  async function refresh() {
    try {
      const sample = end ?? new Date(Date.now() + 2 * 3600_000).toISOString();
      preview = await api.post<MaintenancePreview>('/maintenance/preview', {
        page,
        domain,
        end: sample,
        reason: reason || t('Update auf die neue Version'),
        contact: contact || t('it@beispiel.de'),
        lang
      });
      previewError = '';
    } catch (e) {
      previewError = e instanceof Error ? e.message : String(e);
    }
  }
  // Vorschau nach kurzer Pause neu laden, wenn sich etwas ändert
  $effect(() => {
    JSON.stringify(page);
    void lang;
    void end;
    void reason;
    clearTimeout(timer);
    timer = setTimeout(refresh, 400);
    return () => clearTimeout(timer);
  });

  const kb = (n: number) => `${Math.round(n / 1024)} KB`;

  // ---------- Dateien ----------
  async function onLogo(e: Event) {
    const file = (e.currentTarget as HTMLInputElement).files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) return toasts.show('warn', t('Bitte ein Bild wählen.'));
    const f = await readFile(file);
    page.logo = `data:${f.type};base64,${f.data}`;
  }

  async function onFiles(e: Event) {
    const input = e.currentTarget as HTMLInputElement;
    for (const file of Array.from(input.files ?? [])) {
      const f = await readFile(file);
      const name = safeName(file.name);
      page.files = [...page.files.filter((x) => x.name !== name), { name, ...f }];
    }
    input.value = '';
  }

  function copy(text: string) {
    navigator.clipboard?.writeText(text).then(
      () => toasts.show('ok', t('Kopiert.')),
      () => toasts.show('warn', t('Kopieren nicht möglich – bitte markieren.'))
    );
  }
</script>

<div class="wrap">
  <div class="editor">
    <div class="form">
      <SegmentedControl groupLabel={t('Art der Seite')} options={[t('Einfach'), t('Eigenes HTML (Experte)')]} bind:selected={mode} />

      {#if page.mode === 'simple'}
        <label class="field">{t('Titel')}<input class="input" bind:value={page.title} maxlength="200" /></label>
        <label class="field">
          {t('Text (Markdown)')}
          <textarea class="input area" rows="6" bind:value={page.text} maxlength="20000"></textarea>
          <span class="muted small">{t('**fett**, *kursiv*, [Link](https://…), Listen mit „- “, Überschriften mit „# “')}</span>
        </label>
        <details>
          <summary class="small">{t('Englische Fassung (für Browser, die nicht Deutsch bevorzugen)')}</summary>
          <div class="stack">
            <label class="field">{t('Titel (englisch)')}<input class="input" bind:value={page.title_en} maxlength="200" /></label>
            <label class="field">{t('Text (englisch)')}<textarea class="input area" rows="4" bind:value={page.text_en} maxlength="20000"></textarea></label>
          </div>
        </details>
        <div class="grid2">
          <div class="field">
            <span>{t('Logo')}</span>
            <div class="row">
              {#if page.logo}<img class="logo" src={page.logo} alt={t('Logo')} />{/if}
              <label class="upload">
                <input type="file" accept="image/*" onchange={onLogo} />
                <span>{page.logo ? t('Anderes Bild') : t('Bild wählen')}</span>
              </label>
              {#if page.logo}<Button variant="ghost" size="sm" label={t('Entfernen')} onClick={() => (page.logo = '')} />{/if}
            </div>
          </div>
          <label class="field">
            {t('Farbe')}
            <span class="row"><input type="color" class="color" bind:value={page.color} /><span class="mono small">{page.color}</span></span>
          </label>
          <label class="field">
            {t('Darstellung')}
            <select class="input" bind:value={page.theme}>
              <option value="auto">{t('wie das Gerät (hell/dunkel)')}</option>
              <option value="light">{t('hell')}</option>
              <option value="dark">{t('dunkel')}</option>
            </select>
          </label>
          <label class="field">
            {t('Neu laden (Sekunden, 0 = aus)')}
            <input class="input" type="number" min="0" max="3600" bind:value={page.reload} />
          </label>
        </div>
        <Toggle label={t('Countdown bis zum Ende')} description={t('nur mit bekanntem Ende')} bind:checked={page.countdown} />
        <Toggle label={t('Link zur Statusseite')} description={t('nur, wenn die Statusseite eingeschaltet ist')} bind:checked={page.status_link} />
      {:else}
        <label class="field">
          {t('HTML und CSS')}
          <textarea class="input area mono code" rows="16" spellcheck="false" bind:value={page.html}></textarea>
          <span class="muted small">
            {t('Platzhalter wie unten, dazu {{countdown}} und {{datei:NAME}} für hochgeladene Dateien. Eigene Skripte und externe Inhalte blockiert der Browser (CSP); Bilder, Schriften und Styles nur eingebettet.')}
          </span>
        </label>
        <div class="field">
          <span>{t('Dateien (werden in die Seite eingebettet)')}</span>
          {#if page.files.length}
            <ul class="files">
              {#each page.files as f (f.name)}
                <li>
                  <span class="mono">{f.name}</span>
                  <span class="muted small">{kb((f.data.length * 3) / 4)}</span>
                  <Button variant="ghost" size="sm" label={t('Platzhalter kopieren')} onClick={() => copy(`{{datei:${f.name}}}`)} />
                  <Button variant="ghost" size="sm" label={t('Entfernen')} onClick={() => (page.files = page.files.filter((x) => x.name !== f.name))} />
                </li>
              {/each}
            </ul>
          {/if}
          <label class="upload">
            <input type="file" multiple onchange={onFiles} />
            <span>{t('Dateien hinzufügen')}</span>
          </label>
        </div>
        <label class="field">
          {t('Neu laden mit dem Countdown (0 = aus)')}
          <input class="input" type="number" min="0" max="3600" bind:value={page.reload} />
        </label>
      {/if}
      <p class="muted small">
        {t('Platzhalter:')} <span class="mono">{'{{host}}'}</span>, <span class="mono">{'{{ende}}'}</span> {t('(voraussichtliches Ende)')},
        <span class="mono">{'{{grund}}'}</span>, <span class="mono">{'{{kontakt}}'}</span>, <span class="mono">{'{{status}}'}</span> {t('(Adresse der Statusseite)')}
      </p>
    </div>

    <div class="preview">
      <div class="row">
        <span class="eyebrow" id="{id}-preview">{t('Vorschau')}</span>
        <span class="spacer"></span>
        <SegmentedControl groupLabel={t('Sprache der Vorschau')} options={['DE', 'EN']} selected={lang === 'de' ? 0 : 1} onChange={(i: number) => (lang = i ? 'en' : 'de')} />
      </div>
      {#if previewError}
        <p class="bad small">{previewError}</p>
      {:else if preview}
        <!-- eigener Ursprung (ohne allow-same-origin): kein Zugriff auf diese Seite; Skripte nur,
             soweit die CSP der Wartungsseite sie erlaubt (Countdown) -->
        <iframe title={t('Vorschau der Wartungsseite')} sandbox="allow-scripts" srcdoc={preview.html} aria-labelledby="{id}-preview"></iframe>
        <span class="small" class:bad={preview.size > preview.max_bytes} class:muted={preview.size <= preview.max_bytes}>
          {t('Größe {0} von höchstens {1}', kb(preview.size), kb(preview.max_bytes))}
        </span>
      {/if}
    </div>
  </div>
</div>

<style>
  .wrap {
    container-type: inline-size;
  }
  .editor {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 20px;
    align-items: start;
  }
  @container (max-width: 760px) {
    .editor {
      grid-template-columns: minmax(0, 1fr);
    }
    .preview {
      position: static;
    }
  }
  .form,
  .stack {
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-width: 0;
  }
  .stack {
    margin-top: 10px;
  }
  .grid2 {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 12px;
  }
  .area {
    min-height: 0;
    padding: 10px 12px;
    resize: vertical;
    line-height: 1.5;
  }
  .code {
    font-size: 12.5px;
  }
  .logo {
    max-height: 40px;
    max-width: 120px;
    border-radius: 6px;
  }
  .color {
    width: 48px;
    height: 36px;
    padding: 0;
    border: 1px solid var(--border-input);
    border-radius: 8px;
    background: none;
  }
  .upload {
    position: relative;
    display: inline-flex;
    align-items: center;
    min-height: 36px;
    padding: 0 12px;
    border-radius: var(--radius);
    border: 1px dashed var(--border-input);
    color: var(--text);
    font-size: 13px;
    cursor: pointer;
    width: fit-content;
  }
  .upload input {
    position: absolute;
    inset: 0;
    opacity: 0;
    cursor: pointer;
  }
  .upload:focus-within {
    outline: 2px solid var(--accent);
  }
  .files {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }
  .files li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    color: var(--text);
  }
  .preview {
    position: sticky;
    top: 12px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    min-width: 0;
  }
  iframe {
    width: 100%;
    height: 460px;
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    background: #fff;
  }
  .small {
    font-size: 12px;
  }
  .bad {
    color: var(--bad-text);
  }
  summary {
    cursor: pointer;
    color: var(--text-muted);
  }
  p {
    margin: 0;
  }
</style>
