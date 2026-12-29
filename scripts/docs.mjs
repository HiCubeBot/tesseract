// Prüft die Dokumentation: beide Sprachen vorhanden, interne Links und Sprungmarken gültig (#76).
// Aufruf: node scripts/docs.mjs            – Prüfung, Exit-Code 1 bei Fehlern
//         node scripts/docs.mjs --since <ref> – zusätzlich Hinweis, wenn nur eine Sprache geändert wurde
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join, posix, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const rel = (p) => relative(root, p).split('\\').join('/');

// Gibt es nur auf Deutsch
const GERMAN_ONLY = [/^roadmap\.md$/, /^security-audit-.*\.md$/];

const german = readdirSync(join(root, 'docs')).filter((f) => f.endsWith('.md') && !GERMAN_ONLY.some((r) => r.test(f)));
const english = readdirSync(join(root, 'docs/en')).filter((f) => f.endsWith('.md'));
/** [deutsch, englisch], jeweils ab der Repo-Wurzel */
const pairs = [...new Set([...german, ...english])].map((f) => [`docs/${f}`, `docs/en/${f}`]);
pairs.push(['README.de.md', 'README.md'], ['CHANGELOG.de.md', 'CHANGELOG.md']);

const errors = [];

/** Text ohne Codeblöcke und Code im Fließtext, Zeilen bleiben erhalten */
function prose(text) {
  return text
    .replace(/^[ \t]*(```+|~~~+)[\s\S]*?^[ \t]*\1[ \t]*$/gm, (m) => m.replace(/[^\n]/g, ''))
    .replace(/(`+)(?!`)[^\n]*?[^`\n]\1(?!`)/g, (m) => ' '.repeat(m.length));
}

/** Sprungmarken wie bei GitHub */
function anchors(file) {
  const found = new Set();
  const seen = new Map();
  const text = readFileSync(file, 'utf8').replace(/^[ \t]*(```+|~~~+)[\s\S]*?^[ \t]*\1[ \t]*$/gm, '');
  for (const [, title] of text.matchAll(/^#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$/gm)) {
    const slug = title
      .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
      .replace(/[`*]/g, '')
      .toLowerCase()
      .replace(/[^\p{L}\p{M}\p{N}\p{Pc}\- ]/gu, '')
      .replace(/ /g, '-');
    const n = seen.get(slug) ?? 0;
    seen.set(slug, n + 1);
    found.add(n ? `${slug}-${n}` : slug);
  }
  for (const [, id] of text.matchAll(/<a\s+(?:id|name)="([^"]+)"/g)) found.add(id);
  return found;
}

function checkLinks(file) {
  const text = prose(readFileSync(join(root, file), 'utf8'));
  const links = [
    ...text.matchAll(/\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)/g),
    ...text.matchAll(/\b(?:href|src|srcset)="([^"\s]+)"/g)
  ];
  for (const m of links) {
    const target = m[1];
    if (/^[a-z][a-z0-9+.-]*:/i.test(target) || target.startsWith('//')) continue;
    const where = `${file}:${text.slice(0, m.index).split('\n').length}`;
    const [path, hash] = target.split('#');
    const full = path ? join(root, posix.join(posix.dirname(file), decodeURIComponent(path))) : join(root, file);
    if (!existsSync(full)) errors.push(`${where}: Datei fehlt: ${target}`);
    else if (hash && statSync(full).isFile() && full.endsWith('.md') && !anchors(full).has(decodeURIComponent(hash)))
      errors.push(`${where}: Sprungmarke fehlt: ${target}`);
  }
}

for (const [de, en] of pairs) {
  for (const [file, other] of [
    [de, en],
    [en, de]
  ]) {
    if (!existsSync(join(root, file))) {
      errors.push(`${file}: fehlt (Gegenstück zu ${other})`);
      continue;
    }
    // Umschalter in den ersten Zeilen
    if (!existsSync(join(root, other))) continue;
    const head = readFileSync(join(root, file), 'utf8').split('\n').slice(0, 5).join('\n');
    const link = posix.relative(posix.dirname(file), other);
    if (!head.includes(`](${link})`)) errors.push(`${file}: Umschalter zu ${link} fehlt am Seitenanfang`);
  }
}

// Changelog: in beiden Sprachen dieselben Versionen mit gleichem Datum und gleich vielen Abschnitten
if (existsSync(join(root, 'CHANGELOG.de.md')) && existsSync(join(root, 'CHANGELOG.md'))) {
  const versions = (file) =>
    readFileSync(join(root, file), 'utf8')
      .split(/^## /m)
      .slice(1)
      .map((s) => `${s.split('\n')[0].trim().replace('[Unveröffentlicht]', '[Unreleased]')} (${s.match(/^### /gm)?.length ?? 0} Abschnitte)`);
  const [de, en] = [versions('CHANGELOG.de.md'), versions('CHANGELOG.md')];
  for (const v of de) if (!en.includes(v)) errors.push(`CHANGELOG.md: ${v} fehlt oder weicht ab`);
  for (const v of en) if (!de.includes(v)) errors.push(`CHANGELOG.de.md: ${v} fehlt oder weicht ab`);
}

// Jede Seite steht in der Übersicht ihrer Sprache
for (const [dir, files] of [
  ['docs', readdirSync(join(root, 'docs')).filter((f) => f.endsWith('.md'))],
  ['docs/en', english]
]) {
  const index = readFileSync(join(root, dir, 'README.md'), 'utf8');
  for (const f of files)
    if (f !== 'README.md' && !index.includes(`](${f})`)) errors.push(`${dir}/README.md: ${f} ist nicht verlinkt`);
}

const all = new Set(['README.md', ...pairs.flat(), ...readdirSync(join(root, 'docs')).filter((f) => f.endsWith('.md')).map((f) => `docs/${f}`)]);
for (const f of all) if (existsSync(join(root, f))) checkLinks(rel(join(root, f)));

// Hinweis, wenn nur eine Sprache geändert wurde (kein Fehler)
const since = process.argv.indexOf('--since');
if (since > 0) {
  const diff = execFileSync('git', ['diff', '--name-only', `${process.argv[since + 1]}...HEAD`], { cwd: root, encoding: 'utf8' });
  const changed = new Set(diff.split('\n').filter(Boolean));
  for (const [de, en] of pairs) {
    if (changed.has(de) === changed.has(en)) continue;
    const [has, lacks] = changed.has(de) ? [de, en] : [en, de];
    const text = `Nur ${has} wurde geändert. Bitte prüfen, ob ${lacks} angepasst werden muss.`;
    console.log(process.env.GITHUB_ACTIONS ? `::warning file=${has}::${text}` : `Hinweis: ${text}`);
  }
}

if (errors.length) {
  for (const e of errors) console.error(e);
  console.error(`\n${errors.length} Probleme in der Dokumentation.`);
  process.exit(1);
}
console.log(`Doku: ${pairs.length} Seiten in beiden Sprachen, alle internen Links gültig`);
