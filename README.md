# CV Manager

CV Manager is a multi-user job-application assistant (email + password accounts; each
user only ever sees their own data). It tracks every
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
| `APP_ENV` | Production | `production` turns on the strict checks below (default `development`). |
| `SECRET_KEY` | **Production (mandatory)** | Signs session cookies and derives CSRF tokens. With `APP_ENV=production` the server **refuses to start** if it is missing, shorter than 32 characters or a placeholder. Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. In development a random per-process key is used (sessions end on restart). Changing it logs everyone out. |
| `SESSION_TTL_HOURS` | – | Session lifetime, default 168 (7 days). |
| `COOKIE_SECURE` | Production behind HTTPS | `1` adds the `Secure` flag to the cookies and sends HSTS. Leave it off for plain `http://localhost`. |
| `ALLOW_REGISTRATION` | – | `1`/`0`. Open sign-up; default **on in development, off in production**. |
| `TRUST_PROXY_HEADERS` | Behind a reverse proxy | `1` makes login/sign-up throttling use the last `X-Forwarded-For` entry instead of the proxy's address. Only enable it when a proxy you control sets that header. |
| `GMAIL_OWNER_EMAIL` | – | Account allowed to use the server-wide Gmail mailbox; default is the first registered user. |

`.env` is git-ignored. Never commit it.

### Accounts and data ownership

Register on the login page (or `POST /api/auth/register`). Passwords are hashed with
scrypt, sessions are opaque random tokens kept as SHA-256 in the database and sent in an
`HttpOnly`, `SameSite=Lax` cookie; state-changing requests also need the `X-CSRF-Token`
header (double-submit cookie, handled by the frontend). Login is throttled per IP+email
and per IP, and unknown emails are indistinguishable from wrong passwords.

Every row (applications, resumes, drafts, profile, email suggestions) belongs to a user and
every query filters by it; personal files live in `storage/users/<id>/` (git-ignored).
**Data from the earlier single-user version is adopted by the first account that registers**
(rows are re-owned and `storage/profile.json`, `base_document.tex`, `characteristics_document.md`,
`prompts.json` and `storage/resumes/*` are moved into that user's folder; it is idempotent and
resumes at start-up if interrupted). Register that account yourself *before* exposing a
deployment that holds old data, then set `ALLOW_REGISTRATION=0` if you do not want more users.

### 3. Your profile

Your profile is edited in the Resume Viewer and stored in the database (one per user).
It can be imported once from `storage/users/<your id>/profile.json`; later changes to that file
are ignored. Those files are **git-ignored on purpose**. Create it from the template and fill it in:

```bash
mkdir -p storage/users/1 && cp storage/profile.example.json storage/users/1/profile.json
```

If it is missing, the app falls back to the empty example (and logs a hint), so it
still runs. Generated resumes then simply keep the contact details from your LaTeX
template.

Your resume template (`base_document.tex`) and skills catalogue
(`characteristics_document.md`) also live in `storage/users/<id>/` and hold your real CV text, so
they are **git-ignored too**. The repository ships fictional templates in `storage/`
(`*.example.*`); if a user has no file of their own the app uses those (and logs a hint), and
both can be edited from the Resume Generator's document tabs, which creates the user's copy.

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
python -m Database.seed_mock_data --user-email you@example.com --count 40
```

The account must already be registered; `--reset` deletes only that account's applications and resumes.

**Windows shortcut:** run `powershell -ExecutionPolicy Bypass -File launcher\install-shortcuts.ps1`
once to create "CV Manager" / "Stop CV Manager" desktop shortcuts. They start both
servers hidden and open the browser.

## Testing

```bash
# Backend: ~300 tests (about 40 s). No network, API keys, PostgreSQL or Tectonic needed;
# DeepSeek, Gmail and LaTeX compilation are mocked, PostgreSQL is blocked, and each test runs in a temp dir.
pytest
pytest --cov=backend --cov=ai --cov=Database --cov-report=term-missing   # coverage (pytest-cov)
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
| `tests/test_auth.py` | Register/login/logout/me, password policy, cookies, CSRF, rate limits, 401 on every route, security headers, production start-up checks, legacy-data adoption and migrations |
| `tests/test_isolation.py` | User A vs user B on every resource (applications, files, profile, documents, drafts, jobs, inbox) |
| `tests/test_hardening.py` | Cross-user route matrix, non-ASCII credentials, sign-up throttling, proxy IP, upload limits and path traversal, untrusted LLM output, seed CLI, migration DDL |
| `tests/test_ai_more.py` | LaTeX source safety, LLM wrapper functions, Gmail parsing edge cases |

## Project structure

```
cv-manager/
├── backend/app/
│   ├── main.py            # FastAPI app, CORS, security headers, router registration, /api/health
│   ├── config.py          # environment settings (SECRET_KEY, cookies, registration...)
│   ├── deps.py            # shared Database, current session/user, CSRF check
│   ├── api/               # routers: auth, applications, ats, dashboard, inbox, profile
│   ├── schemas/           # Pydantic request/response models
│   └── services/          # business logic, auth_service, user_storage, background job runner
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
├── storage/               # *.example.* templates; users/<id>/ holds each user's files (git-ignored)
├── launcher/              # Windows start/stop scripts and shortcut installer
├── tests/                 # pytest suite
└── docs/                  # ARCHITECTURE.md, GUIA_DE_LECTURA.md
```

## Known limitations and roadmap

- **Deployment**: run behind an HTTPS reverse proxy with `APP_ENV=production`, a strong `SECRET_KEY`, `COOKIE_SECURE=1` and `TRUST_PROXY_HEADERS=1`; the proxy must also cap request body size (the app refuses resume uploads over 10 MB but the body is read first). CORS is open only to `localhost:5173` in development and not at all in production.
- **Throttling is in memory** (login, password change, sign-up), so it needs the single worker and resets on restart.
- **No password reset / email verification / 2FA** yet; the password policy is length-based (10-256 characters), not a breached-password check. Sign-up reveals whether an email is registered (`email_taken`, required by the contract), mitigated by a per-IP sign-up limit.
- **Gmail is one server-wide mailbox** (`.env`), usable only by `GMAIL_OWNER_EMAIL` or the first user; per-user mailboxes need per-user credentials. `email_suggestions.message_id` is still globally unique.
- **Generated PDF paths** are returned to the owner in API responses (`pdf_path`, `resume_filepath`).
- **In-memory jobs**: background jobs live in the server process, so they are lost on restart and require a single Uvicorn worker. A persistent queue (e.g. RQ, or a jobs table) would remove both limits.
- **Schema migrations** are idempotent `CREATE/ALTER ... IF NOT EXISTS` statements run at start-up, not a versioned tool such as Alembic.
- **Gmail** uses IMAP with an App Password rather than OAuth.
- **LLM output** is validated and clamped but can still be wrong. Review AI-filled fields and generated resumes before sending them.
- **Auto-rejection**: `In Progress` / `Pending` applications sent more than 45 days ago become `Rejected` when the list or dashboard loads.
- **Bundle size**: the frontend ships as one ~800 kB bundle, so route-level code splitting would help.
- **Generated PDFs** in `storage/resumes/` (`draft_<id>_<timestamp>.pdf`) are never cleaned up, even when a draft is discarded.
- **No CI pipeline yet**. A GitHub Actions workflow running the commands in [Testing](#testing) is the natural next step.
