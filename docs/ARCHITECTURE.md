# Architecture

CV Manager is a single-user, locally-run web app. It has three layers plus external
tools, and everything runs on the user's machine except the DeepSeek API and Gmail.

```mermaid
flowchart LR
    subgraph Browser
        UI["React SPA<br/>frontend/src/pages/*"]
        Hooks["React Query hooks<br/>frontend/src/api/*"]
        UI --> Hooks
    end

    subgraph Backend["FastAPI (backend/app)"]
        Routers["api/*<br/>routers"]
        Services["services/*<br/>business logic"]
        Jobs["job_runner<br/>background threads"]
        Routers --> Services
        Routers --> Jobs --> Services
    end

    subgraph AI["ai/ package"]
        DS["deepseek_client"]
        Prompts["prompts"]
        Latex["latex_compiler"]
        Gmail["gmail_client"]
        KB["knowledge_base"]
        Docx["resume_renderer"]
        DS --> Prompts
        DS --> Latex
    end

    DB[("Database/<br/>PostgreSQL or SQLite")]
    Storage[["storage/<br/>.tex, .md, prompts.json,<br/>profile.json, cv_manager.sqlite3,<br/>resumes/ (uploaded + generated PDFs)"]]

    Hooks -- "/api (Vite proxy)" --> Routers
    Services --> DB
    Services --> DS & Gmail & KB & Docx & Latex
    KB & Prompts & Docx --> Storage
    DS -- HTTPS --> DeepSeek[(DeepSeek API)]
    Gmail -- IMAP SSL --> GmailSrv[(Gmail)]
    Latex -- subprocess --> Tectonic[(Tectonic binary)]
```

## Layers and responsibilities

| Layer | Location | Responsibility | Depends on |
|---|---|---|---|
| UI | `frontend/src/pages/` | One folder per route. Local UI state only. | `frontend/src/api`, `types` |
| API client | `frontend/src/api/` | `apiFetch` / `apiPostForm` plus one React Query hook module per router; cache invalidation lives here. | `fetch` |
| Routers | `backend/app/api/` | Parse/validate the request (Pydantic, `Form`, `File`), call one service, map exceptions to status codes. No SQL, no LLM calls. | services, schemas |
| Schemas | `backend/app/schemas/` | Pydantic request/response models, one module per router. Also holds `APPLICATION_STATUSES`. | pydantic |
| Services | `backend/app/services/` | Business rules: CRUD, dashboard aggregates, resume-generation orchestration, inbox suggestions, profile loading, background jobs. | `Database`, `ai` |
| Data access | `Database/` | `Database` class (one shared connection) and the SQL strings in `queries.py`. Schema creation/migration on start-up. | psycopg / sqlite3 |
| Integrations | `ai/` | DeepSeek HTTP client and LLM workflows, prompt store, Tectonic wrapper, Gmail IMAP client, output paths, knowledge-base file I/O, cooperative cancellation. No FastAPI imports. | requests, imaplib, subprocess, python-docx, pypdf |

The dependency direction is strictly `api -> services -> (Database | ai)`. The one place a
router uses `ai` directly is `api/ats.py`, which calls `ai.prompts` for the prompt
list/save endpoints and catches `LatexCompileError`; both are thin enough that a
pass-through service would only add indirection.

## Data model

Created and migrated idempotently by `Database.ensure_schema()` on every start-up
(`Database/database.py`). There is no separate migration tool.

| Table | Purpose | Notes |
|---|---|---|
| `applications` | Tracked job applications | `status` is one of `APPLICATION_STATUSES`; `date_closed` is set when moved to Accepted/Rejected. |
| `resumes` | Uploaded resume files | File stored under `storage/resumes/`; only path and name in the DB (`file_data` is a legacy column). Deleted when no application/draft references it. |
| `resume_drafts` | Generated tailored resumes | `resume_json` (JSONB / TEXT on SQLite), `resume_latex`, path to the PDF in `storage/resumes/` (`docx_path` is a legacy column, no longer used). |
| `resume_draft_messages` | Chat history per draft | Cascade-deleted with the draft. |
| `email_suggestions` | Inbox agent output | `state` = `pending` / `accepted` / `dismissed` / `ignored` (not job-related, never re-sent to the LLM). `message_id` is unique, so a mail is only processed once. |

### PostgreSQL vs SQLite

`Database()` tries PostgreSQL (`DB_*` env vars, 2-second timeout) and otherwise falls
back to `storage/cv_manager.sqlite3` (override with `CV_MANAGER_SQLITE_PATH`),
logging a warning. All SQL is written for PostgreSQL; on SQLite the class rewrites `%s`
to `?`, `NOW()` to `CURRENT_TIMESTAMP`, drops `NULLS LAST/FIRST`, serialises `Jsonb` and
dates to text, and converts the known date columns back to `date`/`datetime` on read.
Services therefore see identical rows on both engines.

## Main flows

### 1. Add an application with the AI assistant

```mermaid
sequenceDiagram
    participant UI as AddApplicationPage
    participant R as POST /api/applications/analyze
    participant S as application_assistant
    participant D as deepseek_client
    UI->>R: job posting, URL, optional CV file (multipart)
    R->>S: analyze()
    S->>S: extract CV text (PDF/DOCX/JSON/txt) or use knowledge base
    S->>D: analyze_application()
    D-->>S: JSON (untrusted)
    S-->>R: fields coerced and clamped (status, 0-100 scores, 1-10 interest)
    R-->>UI: ApplicationDraftOut (nothing saved)
    UI->>UI: user reviews/edits
    UI->>R: POST /api/applications (multipart, optional resume file)
```

### 2. Generate a tailored resume (Resume Generator)

1. `POST /api/ats/generate` starts a job via `job_runner.start_job` (8-minute limit) and
   returns `job_id`. The page polls `GET /api/ats/jobs/{id}` every 2 s.
2. `ats_service.generate_draft` loads `base_document.tex` and
   `characteristics_document.md`, then runs two DeepSeek pipelines **in parallel threads**:
   - **LaTeX/PDF** (`deepseek_client.generate_tailored_resume`): generate LaTeX ->
     compile with Tectonic -> on error, send the log back to the LLM to fix (up to 2x) ->
     if the PDF has more than one page, ask the LLM to shorten -> extract the PDF text and
     ask the LLM for an ATS score + keywords.
   - **Structured JSON** (`deepseek_client.generate_resume`): same inputs, returns
     the resume as JSON, stored with the draft (and used by Add Application).
3. Contact details from the stored profile overwrite the LLM's, and the draft is inserted. Only then is the previous draft deleted, so a
   failed or stopped run never loses the user's last good draft.
4. Chat edits (`POST /api/ats/drafts/{id}/chat`) follow the same pattern with the
   `refine_*` functions and append an assistant message to the chat.

**Cancellation.** Threads cannot be killed, so `ai.cancellation` binds a
`threading.Event` to each job thread (and to the two worker threads it spawns).
`deepseek_client` checks it before and after every HTTP call, and services check it
before writing to the DB. "Stop" and the time limit both set the event.

### 3. Gmail inbox agent

1. `POST /api/inbox/sync` starts a job running `inbox_service.sync_inbox`.
2. `gmail_client.fetch_job_emails` logs in over IMAP with an App Password, opens INBOX
   **read-only**, lists messages from the last `GMAIL_LOOKBACK_DAYS`, fetches headers with
   `BODY.PEEK`, skips `Message-ID`s already stored, and keeps only those whose
   sender/subject match job keywords or a tracked company (max 40 per sync).
3. Emails are sent to DeepSeek in batches of 8 with the list of tracked applications.
   `_clean_result` validates each answer (unknown category -> `other_update`, invented
   application id -> `None`, unknown status -> `None`).
4. Each email becomes an `email_suggestions` row (`pending`, or `ignored` if not job
   related). The user accepts (optionally overriding application/status, or creating a
   new application) or dismisses each one on the Inbox page. Accepting appends a dated
   note to the application and sets status / interview date / `date_closed`.

## Files under `storage/`

| File | Tracked in git | Used by |
|---|---|---|
| `base_document.example.tex` | yes | Fictional LaTeX template; fallback when `base_document.tex` is missing. |
| `base_document.tex` | **no** (personal data) | Your LaTeX template; the LLM copies its preamble/header and rewrites the body. Editable in the UI. |
| `characteristics_document.example.md` | yes | Fictional skills catalogue; fallback when the real one is missing. |
| `characteristics_document.md` | **no** (personal data) | Full catalogue of skills/projects/experience the LLM may use. Editable in the UI. |
| `prompts.json` | yes (`{}`) | User overrides of system prompts (`ai/prompts.py`). |
| `profile.example.json` | yes | Empty template; fallback when `profile.json` is missing. |
| `profile.json` | **no** (personal data) | Imported once into the `profile` table, then ignored. |
| `resumes/` | no | Uploaded resumes and generated draft PDFs. |
| `cv_manager.sqlite3` | no | SQLite fallback database. |

All paths are relative to the working directory, so the backend must be started from
the repository root.

## Frontend structure

- `App.tsx` defines routes inside `AppShell` (top nav): Dashboard `/`, Applications,
  Add Application, Resume Viewer (`/profile`), Resume Generator (`/ats`), Inbox,
  Job Sites (static list of links).
- Server state is owned by TanStack React Query; mutations invalidate the affected
  queries (`['applications']`, `['dashboard-overview']`, ...).
- Long jobs are tracked with `usePersistentState` (localStorage), so a running
  generation survives switching pages or reloading.
- The Resume Generator can hand a generated draft to Add Application through router
  state (`navigate('/applications/new', { state })`).
- Markdown preview uses `marked` + `DOMPurify`; charts use Recharts; styling is
  Tailwind v4 with tokens in `theme/tokens.ts`.

## Deployment model and its limits

This is a local tool, not a multi-user service:

- No authentication; CORS allows only `http://localhost:5173`.
- Background jobs live in memory in one process (`uvicorn` must run with one worker);
  they are lost on restart (the frontend shows a "task was interrupted" message on 404).
- One shared DB connection; SQLite access is serialised with a lock.
- `launcher/*.ps1` start/stop both servers on Windows and create desktop shortcuts.
