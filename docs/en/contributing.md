# Contributing & Git workflow

[Deutsch](../contributing.md) · **English**

## Project layout

```
tesseract/
├─ frontend/          Svelte 5 + Vite (TypeScript) – web UI
├─ backend/           Python 3.13, FastAPI, managed with uv – controller
│  ├─ src/tesseract/  application code
│  └─ tests/          pytest
├─ agent/             agent for further nodes (Python, uv)
├─ docker/            Caddy image, Compose template for nodes, Grafana dashboards
├─ docs/              documentation (German), docs/en/ English
├─ scripts/           repository checks
├─ Dockerfile         controller image (builds frontend + backend)
└─ compose.yaml       controller + Caddy
```

## Development

Backend (port 8000):

```bash
cd backend
uv sync
cp .env.example .env
uv run tesseract
```

Frontend (port 5173, forwards `/api` to the backend):

```bash
cd frontend
npm install
npm run dev
```

Details: [backend.md](backend.md), [frontend.md](frontend.md), [agent.md](agent.md#development).

## Branches

- **`main`** is the main branch and always works. Nobody develops directly on `main`.
- Every feature gets its own branch from `main`, e.g.:
  - `feature/host-wizard`
  - `fix/caddy-reload`
  - `docs/roadmap-phase-2`
- When the feature is done, open a **pull request** against `main` and merge it afterwards.

```bash
git switch main && git pull
git switch -c feature/<name>
# … develop, commit …
git push -u origin feature/<name>
gh pr create --base main --fill
```

## Commits

- Personal rules (e.g. your own commit email) belong in a local `LOCAL-RULES.md` in the project folder. It
  is listed in `.gitignore` and not checked in.
- Before a PR, run:
  - `cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .`
  - `cd agent && uv run pytest && uv run ruff check . && uv run ruff format --check .`
  - `cd frontend && npm run check && npm run build`
  - `node scripts/docs.mjs` (if you changed documentation)

Code comments and commit messages are in German.

## Documentation in two languages

- Every page exists in German (`docs/<name>.md`) and English (`docs/en/<name>.md`) with the **same file
  name**. The same goes for `README.md` and `CHANGELOG.md` (English), `README.de.md` and
  `CHANGELOG.de.md` (German). The release notes are generated from both changelogs.
- **Always make changes in both languages, in the same PR.** Links stay within a language.
- Only in German: roadmap and old audit reports.
- `node scripts/docs.mjs` checks whether both versions exist and whether all internal links and anchors work.
  The CI runs it too and points out in the PR if only one language was changed.
- Use the names from the web interface: `frontend/src/lib/i18n/en.json` (German → English). Common terms:

| German | English |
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
