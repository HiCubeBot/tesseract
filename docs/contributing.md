# Mitarbeit & Git-Workflow

**Deutsch** · [English](en/contributing.md)

## Aufbau des Projekts

```
tesseract/
├─ frontend/          Svelte 5 + Vite (TypeScript) – Weboberfläche
├─ backend/           Python 3.13, FastAPI, verwaltet mit uv – Controller
│  ├─ src/tesseract/  Anwendung
│  └─ tests/          pytest
├─ agent/             Agent für weitere Nodes (Python, uv)
├─ docker/            Caddy-Image, Compose-Vorlage für Nodes, Grafana-Dashboards
├─ docs/              Dokumentation (Deutsch), docs/en/ Englisch
├─ scripts/           Prüfungen für das Repository
├─ Dockerfile         Controller-Image (baut Frontend + Backend)
└─ compose.yaml       Controller + Caddy
```

## Entwicklung

Backend (port 8000):

```bash
cd backend
uv sync
cp .env.example .env
uv run tesseract
```

Frontend (port 5173, leitet `/api` an das Backend weiter):

```bash
cd frontend
npm install
npm run dev
```

Mehr dazu: [backend.md](backend.md), [frontend.md](frontend.md), [agent.md](agent.md#entwicklung).

## Branches

- **`main`** ist der Hauptbranch und immer lauffähig. Auf `main` wird nicht direkt entwickelt.
- Jedes Feature bekommt einen eigenen Branch von `main`, z. B.:
  - `feature/host-assistent`
  - `fix/caddy-reload`
  - `docs/roadmap-phase-2`
- Ist das Feature fertig, wird ein **Pull Request** gegen `main` erstellt und danach gemergt.

```bash
git switch main && git pull
git switch -c feature/<name>
# … entwickeln, committen …
git push -u origin feature/<name>
gh pr create --base main --fill
```

## Commits

- Persönliche Regeln (z. B. eigene Commit-E-Mail) gehören in eine lokale `LOCAL-RULES.md`
  im Projektordner. Sie steht in `.gitignore` und wird nicht eingecheckt.
- Vor einem PR müssen laufen:
  - `cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .`
  - `cd agent && uv run pytest && uv run ruff check . && uv run ruff format --check .`
  - `cd frontend && npm run check && npm run build`
  - `node scripts/docs.mjs` (wenn sich die Doku geändert hat)

Kommentare im Code und Commit-Nachrichten sind deutsch.

## Doku in zwei Sprachen

- Jede Seite gibt es auf Deutsch (`docs/<name>.md`) und Englisch (`docs/en/<name>.md`) mit **gleichem
  Dateinamen**. Ebenso `README.md` und `CHANGELOG.md` (Englisch), `README.de.md` und
  `CHANGELOG.de.md` (Deutsch). Aus beiden Changelogs entstehen die Release-Notizen.
- **Änderungen immer in beiden Sprachen, im selben PR.** Links bleiben in ihrer Sprache.
- Nur auf Deutsch: Roadmap und alte Audit-Berichte.
- `node scripts/docs.mjs` prüft, ob es beide Fassungen gibt und ob alle internen Links und Sprungmarken
  stimmen. Die CI ruft es auch auf und weist im PR darauf hin, wenn nur eine Sprache geändert wurde.
- Bezeichnungen wie in der Oberfläche verwenden: `frontend/src/lib/i18n/en.json` (Deutsch → Englisch).
  Häufige Begriffe:

| Deutsch | Englisch |
|---|---|
| Oberfläche | web interface |
| Nutzer / Person | users / person |
| Gerät sperren | revoke device |
| vorläufig gesperrt | suspended |
| Freigabe | grant, access |
| Anmeldung | sign-in |
| Bereich (Host) | area |
| Netz | network |
| Abweichung | drift |
| übertragen | apply |
| Auto-Sperre | auto-ban |
| Zertifizierungsstelle | certificate authority |
| Zwischenzertifikat | intermediate certificate |
| Beitritts-Token | join token |
| Vorschaubild | preview image |
| Wartungsfenster | maintenance window |
| Prüfsummenkette | checksum chain |
