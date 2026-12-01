# CV Manager

CV Manager is a local, single-user job-application assistant. It tracks every
application in one place, uses the DeepSeek LLM to pre-fill new applications from a
pasted job posting, generates a one-page resume tailored to each job (LaTeX compiled to
PDF with Tectonic), scores it against the posting like an ATS would, and
reads your Gmail inbox to suggest status updates such as "interview scheduled" or
"rejected". A FastAPI backend serves a React + TypeScript dashboard, with PostgreSQL or
a zero-setup SQLite fallback for storage.

## Features

- **Dashboard**: KPIs (total, average ATS score, keyword match of `In Progress` applications), applications per month, status breakdown, top opportunities and a sortable pipeline.
- **Application tracker**: create, edit and delete applications, attach a resume file and open it inline.
- **AI "Add Application"**: paste a posting (any language) and optionally drop a CV (PDF/DOCX/JSON/text). DeepSeek fills company, title, cleaned description, skills you have and lack, ATS score, keyword match, interest level and notes for you to review.
- **Resume Generator**:
  - Generates a tailored LaTeX resume from your template and skills catalogue, compiles it, auto-fixes compile errors and shortens it to one page.
  - Scores the final PDF text against the posting.
  - Lets you refine the resume by chat (typed or dictated with browser speech-to-text).
  - An "admissibility" slider controls how far the model may go beyond your real skills.
  - Long jobs run in the background and can be stopped at any time.
- **Editable knowledge base and prompts**: edit the LaTeX template (with PDF preview), the Markdown skills document and every system prompt from the UI. Output-format contracts are locked, so custom prompts cannot break parsing.
- **Inbox agent**: read-only IMAP scan of recent Gmail messages. A keyword pre-filter keeps unrelated mail away from the LLM. DeepSeek classification produces suggestions you accept or dismiss, and nothing changes without your click.
- **Resume Viewer** to edit, reorder and permanently save your profile, and **Job Sites** quick links.
- **Windows launcher**: desktop shortcuts that start or stop both servers.

## Tech stack

| Area | Technology |
|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic v2, Uvicorn |
| Data | PostgreSQL via psycopg 3, automatic SQLite fallback |
| AI / documents | DeepSeek chat-completions API (`requests`), Tectonic (LaTeX to PDF), pypdf, python-docx |
| Email | Gmail over IMAP (`imaplib`, App Password) |
| Frontend | React 19, TypeScript 6, Vite 8, TanStack React Query, React Router 7, Tailwind CSS 4, Recharts, marked + DOMPurify |
| Quality | pytest + FastAPI TestClient, ruff; vitest, `tsc`, oxlint |

## Architecture overview

```mermaid
flowchart LR
    UI["React SPA<br/>(Vite :5173)"] -- "/api via Vite proxy" --> API["FastAPI routers<br/>backend/app/api"]
    API --> SVC["Services<br/>backend/app/services"]
    API --> JOBS["Background jobs<br/>(threads, cancellable)"] --> SVC
    SVC --> DB[("Database/<br/>PostgreSQL or SQLite")]
    SVC --> AI["ai/ package"]
    AI --> DS[(DeepSeek API)]
    AI --> TEC[(Tectonic)]
    AI --> GM[(Gmail IMAP)]
    AI --> ST[["storage/<br/>template, skills doc,<br/>prompts, profile"]]
```

Requests flow `api -> services -> Database / ai`. Routers only validate input and map
errors to HTTP codes, services hold the business rules, `Database/` owns all SQL, and
`ai/` wraps every external tool. Resume generation and inbox sync take minutes, so they
run as background jobs that the frontend polls. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the data model, sequence diagrams and
design decisions. A Spanish code-reading guide is in
[docs/GUIA_DE_LECTURA.md](docs/GUIA_DE_LECTURA.md).

## Setup

### Prerequisites

- **Python 3.11+** (verified with 3.13)
- **Node.js 20.19+ or 22.12+** (required by Vite 8) and npm
- **Tectonic**: only needed to compile resumes to PDF (see below). Everything else, including the test suite, works without it.
- Optional: **PostgreSQL**. Without it the app uses `storage/cv_manager.sqlite3` automatically.
- Optional: a **DeepSeek API key** (AI features) and a **Gmail App Password** (inbox agent).

### 1. Backend

```bash
git clone <repo-url> cv-manager && cd cv-manager
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt   # or requirements.txt for runtime only
```

### 2. Environment variables

```bash
cp .env.example .env               # Windows: copy .env.example .env
```

| Variable | Required for | Notes |
|---|---|---|
| `DEEPSEEK_API_KEY` | All AI features | Get one at platform.deepseek.com. |
| `DEEPSEEK_MODEL` | – | Optional, default `deepseek-flash`. |
| `GMAIL_ADDRESS` | Inbox agent | Your Gmail address. |
| `GMAIL_APP_PASSWORD` | Inbox agent | A [Google App Password](https://myaccount.google.com/apppasswords) (needs 2-step verification), **not** your normal password. |
| `GMAIL_LOOKBACK_DAYS` | – | Days of mail to scan, default 14. |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL | Optional; defaults `localhost:5432/resume_manager` as `postgres`. If the connection fails, SQLite is used and a warning is logged. |
| `CV_MANAGER_SQLITE_PATH` | – | Optional SQLite file location. |

`.env` is git-ignored. Never commit it.

### 3. Your profile

Your profile is edited in the Resume Viewer and stored in the database. It is imported
once from `storage/profile.json`; later changes to that file are ignored. The file is **git-ignored on
purpose**. Create it from the template and fill it in:

```bash
cp storage/profile.example.json storage/profile.json
```

If it is missing, the app falls back to the empty example (and logs a hint), so it
still runs. Generated resumes then simply keep the contact details from your LaTeX
template.

Your resume template (`storage/base_document.tex`) and skills catalogue
(`storage/characteristics_document.md`) hold your real CV text, so they are
**git-ignored too**. The repository ships fictional templates next to them; copy and
edit those:

```bash
cp storage/base_document.example.tex storage/base_document.tex
cp storage/characteristics_document.example.md storage/characteristics_document.md
```

If they are missing, the app uses the examples (and logs a hint). Both can then be
edited from the Resume Generator's document tabs.

### 4. Tectonic (LaTeX engine)

Tectonic is a single self-contained binary that downloads LaTeX packages on first use,
so no TeX Live installation is needed. The app looks for `tectonic` on your `PATH`, then
at `bin/tectonic` (`bin/tectonic.exe` on Windows) inside the repo. `bin/` is git-ignored.

- macOS: `brew install tectonic`
- Linux / macOS (any): `curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net | sh`, then move `tectonic` to your `PATH` or to `bin/`
- Windows: download the `x86_64-pc-windows-msvc` zip from the [Tectonic releases](https://github.com/tectonic-typesetting/tectonic/releases) and put `tectonic.exe` in `bin/`, or use `conda install -c conda-forge tectonic`
- Check: `tectonic --version`

Without Tectonic, the PDF preview and resume generation return a clear
"Tectonic ... was not found" error, and the rest of the app works normally.

### 5. Frontend

```bash
cd frontend
npm ci
```

## Running

From the **repository root** (paths such as `storage/` are relative to it):

```bash
# Terminal 1 - backend on :8000
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 - frontend on :5173 (proxies /api to :8000)
cd frontend && npm run dev
```

Then open http://localhost:5173. Interactive API docs are at http://localhost:8000/docs.

Optional demo data for the dashboard (fictional companies):

```bash
python -m Database.seed_mock_data --count 40
```

**Windows shortcut:** run `powershell -ExecutionPolicy Bypass -File launcher\install-shortcuts.ps1`
once to create "CV Manager" / "Stop CV Manager" desktop shortcuts. They start both
servers hidden and open the browser.

## Testing

```bash
# Backend: 133 tests. No network, API keys, PostgreSQL or Tectonic needed;
# DeepSeek, Gmail and LaTeX compilation are mocked, and each test runs in a temp dir.
pytest
ruff check .

# Frontend
cd frontend
npm test            # vitest
npm run typecheck   # tsc --noEmit
npm run lint        # oxlint
npm run build       # production build
```

| Test file | Covers |
|---|---|
| `tests/test_api.py` | Every router through FastAPI `TestClient`, including error mapping and background-job polling |
| `tests/test_services.py` | Applications, dashboard aggregates, AI assistant sanitising, profile fallback, resume generation/refinement/cancellation, inbox agent, job runner |
| `tests/test_deepseek_client.py` | HTTP error mapping, token-budget retries, JSON repair, LaTeX fix/shorten loop, ATS score coercion |
| `tests/test_ai_helpers.py` | Prompt store, knowledge base, Tectonic wrapper, output paths, Gmail parsing and a fake IMAP session |
| `tests/test_database_*.py` | SQLite fallback, SQL translation, date handling, PostgreSQL rollback |

## Project structure

```
cv-manager/
├── backend/app/
│   ├── main.py            # FastAPI app, CORS, router registration, /api/health
│   ├── deps.py            # shared Database dependency
│   ├── api/               # routers: applications, ats, dashboard, inbox, profile
│   ├── schemas/           # Pydantic request/response models
│   └── services/          # business logic + background job runner
├── Database/
│   ├── database.py        # PostgreSQL connection with SQLite fallback, schema/migrations
│   ├── queries.py         # all SQL (PostgreSQL dialect)
│   └── seed_mock_data.py  # demo data CLI
├── ai/
│   ├── deepseek_client.py # LLM client + resume/ATS/inbox workflows
│   ├── prompts.py         # system prompts and user overrides
│   ├── latex_compiler.py  # Tectonic wrapper
│   ├── gmail_client.py    # read-only IMAP client
│   ├── resume_renderer.py # output paths for generated PDFs
│   ├── knowledge_base.py  # template / skills document I/O
│   └── cancellation.py    # cooperative "Stop" for background jobs
├── frontend/src/
│   ├── api/               # fetch client + React Query hooks per router
│   ├── pages/             # dashboard, applications, add-application, ats, inbox, profile, job-sites
│   ├── components/layout/ # AppShell (navigation)
│   ├── types/ theme/ utils/
├── storage/               # prompts.json + *.example.* templates (your real CV files are git-ignored)
├── launcher/              # Windows start/stop scripts and shortcut installer
├── tests/                 # pytest suite
└── docs/                  # ARCHITECTURE.md, GUIA_DE_LECTURA.md
```

## Known limitations and roadmap

- **Single user, local only**: there is no authentication, and CORS is restricted to `localhost:5173`. Do not expose the server on a network.
- **In-memory jobs**: background jobs live in the server process, so they are lost on restart and require a single Uvicorn worker. A persistent queue (e.g. RQ, or a jobs table) would remove both limits.
- **Schema migrations** are idempotent `CREATE/ALTER ... IF NOT EXISTS` statements run at start-up, not a versioned tool such as Alembic.
- **Gmail** uses IMAP with an App Password rather than OAuth.
- **LLM output** is validated and clamped but can still be wrong. Review AI-filled fields and generated resumes before sending them.
- **Auto-rejection**: `In Progress` / `Pending` applications sent more than 45 days ago become `Rejected` when the list or dashboard loads.
- **Bundle size**: the frontend ships as one ~800 kB bundle, so route-level code splitting would help.
- **Generated PDFs** in `storage/resumes/` (`draft_<id>_<timestamp>.pdf`) are never cleaned up, even when a draft is discarded.
- **No CI pipeline yet**. A GitHub Actions workflow running the commands in [Testing](#testing) is the natural next step.
