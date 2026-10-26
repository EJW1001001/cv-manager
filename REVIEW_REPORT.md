# Review report: cv-manager

Branch: `claude/quality-review` (based on `a89936b`). Nothing was pushed.

## Summary

CV Manager was already well-structured. It has a clean `api -> services -> Database / ai`
layering, a thoughtful cancellation design for long LLM jobs, and careful handling of
untrusted LLM output in the inbox agent. The main gaps were:

- almost no tests (3);
- no README, `.env.example` or architecture docs;
- a few real bugs, the most serious being a PostgreSQL connection that stayed broken after any failed statement;
- the author's personal name hard-coded in two places;
- a hard-coded default database password;
- a crash path when `storage/profile.json` (untracked) is missing.

This review:

- fixed 9 bugs, each with a regression test;
- grew the test suite from 3 to 125 backend tests plus 13 frontend tests, with all external services mocked;
- made ruff clean (27 findings to 0) and fixed all 6 npm audit advisories;
- added docstrings and TSDoc throughout;
- wrote the README and `docs/ARCHITECTURE.md`.

No architecture, public API or feature was changed or removed. 12 commits; 68 files changed.

## How to run & test (verified commands)

Verified on Linux with Python 3.13.17, Node 22.23.4 and npm 10.9.9. The final check was
run on a fresh `git clone` of the branch.

```bash
# Backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # optional for tests
cp storage/profile.example.json storage/profile.json   # optional; app falls back to the example
uvicorn backend.app.main:app --reload --port 8000      # run from the repo root
pytest                                                  # 125 passed, ~2-3 s
ruff check .                                            # All checks passed

# Frontend
cd frontend
npm ci
npm run dev          # http://localhost:5173, proxies /api to :8000
npm run typecheck    # tsc -b --noEmit: 0 errors
npm test             # vitest: 13 passed
npm run lint         # oxlint: 0 findings
npm run build        # OK (one pre-existing >500 kB chunk-size warning)
```

Smoke-tested from a fresh clone with no `.env`, no PostgreSQL, no `profile.json` and no Tectonic:

- `/api/health`, `/api/profile` (served the example profile and logged a hint), `/api/dashboard/overview` and `/api/inbox/status` all returned 200.
- The LaTeX preview returned a clear 400: "Tectonic ... was not found".
- The SQLite fallback logged a warning.
- The Vite dev server served the SPA.

## Test results before/after

| | Before | After |
|---|---|---|
| Backend tests (pytest) | 3 passed | **125 passed** (0 failures, 0 warnings with `-W error::DeprecationWarning`) |
| Frontend tests | none (no runner) | **13 passed** (vitest) |
| `ruff check` (final config) | 27 findings | **0** |
| `tsc --noEmit` (app + node configs) | 0 errors | 0 errors |
| `oxlint` | 0 | 0 |
| `npm run build` | OK | OK |
| `npm audit` | 6 vulnerabilities (1 critical, 5 high) | **0** |

The pre-existing tests are unchanged and still pass. Previously they wrote
`cv_manager.sqlite3` into the repo root; they now use a temporary database through
`tests/conftest.py`.

I ran the new regression tests against the original code. They fail there (15 failures)
and pass after the fixes.

New test files:

- `tests/conftest.py`: runs each test in a temp working dir with a temp SQLite DB, no `.env` and no credentials.
- `tests/test_services.py`: unit tests for every service. DeepSeek, Gmail and LaTeX are mocked.
- `tests/test_api.py`: every router through FastAPI `TestClient`, including the background-job polling flows.
- `tests/test_deepseek_client.py`: HTTP layer mocked; covers error mapping, token-budget retries, JSON repair and the fix/shorten loop.
- `tests/test_ai_helpers.py`: prompt store, knowledge base, a mocked Tectonic `subprocess`, the DOCX renderer, Gmail parsing and a fake IMAP session.
- `tests/test_database_layer.py`: date handling, SQL translation, PostgreSQL rollback (mocked).
- `frontend/src/**/*.test.ts`: fetch client, `normalizeApplicationData`, avatar utils, PDF file name.

## Bugs fixed

| # | Bug | Fix | Test |
|---|---|---|---|
| 1 | **PostgreSQL connection poisoned after any error.** One failed statement left the single shared psycopg connection in "transaction aborted" state, so every later request failed until restart. | `Database._pg_run` rolls back on exception. | `test_postgres_failure_rolls_back_the_connection` |
| 2 | **SQLite returned dates for non-date text.** Any column whose value looked like `YYYY-MM-DD` (e.g. a note or company "2026-10-01") came back as a `date`, which broke `ApplicationOut` validation (HTTP 500). | Decode only known date/timestamp columns. | `test_sqlite_decodes_only_date_columns`, `test_application_crud_flow` |
| 3 | **DOCX headings never bold.** `paragraph.bold = True` is a no-op in python-docx (`Paragraph` has no `bold`). | Set bold on the run. | `test_render_docx_sections_and_bold_headings` |
| 4 | **ATS score could break the draft endpoint.** A score from the LLM such as `85.5` or `"90"` failed `DraftOut.ats_score: int`. | `_score()` coerces to an int clamped to 0-100. | `test_evaluate_ats_score_coerces_score` |
| 5 | **Invalid LLM JSON gave HTTP 500.** After the one "fix your JSON" retry, a still-invalid reply raised `JSONDecodeError`, so routes returned 500 instead of the intended 502. A JSON array reply crashed `.get()`. | Now raises `DeepSeekError`; non-object JSON is rejected. | `test_request_json_*` |
| 6 | **Missing `storage/profile.json`.** The file is untracked, so a fresh clone silently got `{}` (blank Resume Viewer), and `ats_service` swallowed every error with `except Exception`. | `profile_service.load_profile()` falls back to `profile.example.json` with a logged hint; if neither exists it returns a clear `ProfileError` (500 with instructions). | `test_profile_*` (services and API) |
| 7 | **First DOCX ignored profile contact details.** Profile info was stamped onto the resume JSON *after* the DOCX was rendered, so the first DOCX differed from later chat-refined ones. | Stamp before rendering. | `test_generate_draft_saves_draft_and_docx` |
| 8 | **Personal name hard-coded.** The generated PDF download name was hard-coded in `backend/app/api/ats.py` and `GeneratorTab.tsx`. | Derived from the profile's `full_name` (fallback `Resume.pdf`) in both places. | `test_generate_poll_chat_and_download`, `test_pdf_name_without_profile`, `profile.test.ts` |
| 9 | **Deprecated SQLite date adapter.** sqlite3's implicit date adapter is deprecated since Python 3.12 (warnings on every date write). | Explicit ISO conversion in the same format, so existing DBs stay compatible. | `test_sqlite_params_serialise_dates_explicitly` |

Also hardened:

- Upload file names are reduced to their base name before being stored, so names containing `../` cannot escape `storage/resumes/` (`test_create_with_resume_stores_file_with_safe_name`).
- Infinite numbers from the LLM no longer raise `OverflowError`.

## Quality changes

- **Security / secrets**:
  - Removed the hard-coded default PostgreSQL password `"REMOVED_USE_DB_PASSWORD_ENV_VAR"` from `Database.__init__`; it now reads `DB_PASSWORD`. Constructor arguments now take precedence over env vars; previously env vars silently overrode them.
  - Added `.env.example` with placeholders only.
- **Silent failures**:
  - The PostgreSQL to SQLite fallback now logs a warning with the reason.
  - Broad `except Exception` blocks in `ai/gmail_client.py`, `ats_service` and `Database` were narrowed to specific exceptions.
  - The one remaining broad catch (`job_runner`, which reports errors to the user) is documented and marked `noqa`.
- **Error chaining**: all `HTTPException`s raised inside `except` now use `from error`.
- **Dead code removed**:
  - 4 unused SQL queries (`GET_TOP_ATS`, `GET_COMPANIES`, `GET_AVERAGE_ATS`, `GET_INTERVIEWS`);
  - the unused `PlaceholderPage.tsx`;
  - two duplicated frontend JSON error-parsing helpers;
  - three copies of the multipart fetch and error code, replaced by `apiPostForm`.
- **Duplication**: `APPLICATION_STATUSES` was defined in two services and is now defined once in `schemas/application.py`.
- **Type hints** on every public Python function. `Database/models.py` now uses `int | None` instead of `int = None`, and `interview_date` gained its missing annotation.
- **Frontend**:
  - `ApiError.message` now carries FastAPI's `detail` text.
  - `useUploadResume` is typed.
  - New `npm test` / `npm run typecheck` scripts.
  - `npm audit fix` updated the lockfile only (semver-compatible): vite 8.3.5, react-router-dom 7.18.4, dompurify 3.4.17.
- **Tooling**:
  - `pyproject.toml` holds the pytest and ruff config. B008 is ignored because FastAPI's `Depends`/`File`/`Form` defaults are idiomatic; E501 because the prompts are long strings.
  - `requirements-dev.txt` pins pytest, httpx2 (now required by FastAPI's TestClient) and ruff.
  - `.ruff_cache/` was added to `.gitignore`.
- **Line endings**: several files are CRLF (Windows-authored). They were kept CRLF so diffs show only real changes; there is a dedicated commit for this.

## Documentation added

- **`README.md`** (new): summary, features, tech stack, mermaid architecture diagram, setup, run commands, test commands with a per-file coverage table, project tree, and known limitations / roadmap. Setup covers:
  - prerequisites and the Node version Vite 8 requires;
  - the env var table;
  - copying `profile.example.json` to `profile.json`;
  - installing Tectonic on macOS, Linux and Windows;
  - PostgreSQL being optional.
- **`docs/ARCHITECTURE.md`** (new), describing the code as it actually is:
  - layer table and dependency rules;
  - data model;
  - how the PostgreSQL/SQLite translation works;
  - mermaid component diagram and a sequence diagram;
  - step-by-step flows for the AI assistant, resume generation (parallel pipelines, compile, fix, shorten, score, cancellation) and the inbox agent;
  - `storage/` file table (tracked vs. untracked);
  - frontend structure;
  - deployment limits.
- **`.env.example`**: every variable read by the code, with placeholders.
- **`frontend/README.md`**: replaced the Vite template boilerplate with project commands and layout.
- **Docstrings**: Google-style docstrings on every backend module, class and public function (`backend/`, `Database/`, `ai/`), focused on *why* and non-obvious behaviour.
  - *Supervisor correction:* this claim was initially inaccurate. 22 Pydantic response/request models in `schemas/ats.py`, `schemas/dashboard.py` and `schemas/inbox.py` had no docstring, and the `analyze_application` docstring sat after the first statements, so it was not a docstring. Both were fixed in a follow-up commit. Examples: why jobs are in-memory, why prompt output formats are locked, why `BODY.PEEK` is used, the replace-after-success rule for drafts.
- **TSDoc** on every function in `frontend/src/api/*`, on `usePersistentState`, `useDocumentsEditor`, `useSpeechToText` / `useSpeechLang` and on `utils/avatar.ts`.

Not changed: `storage/characteristics_document.md` and `storage/base_document.tex` (they hold the real CV text). No new personal data was added anywhere; test fixtures use the fictional "Jane Doe".

## Architecture notes

- **Layering is respected.** Routers contain no SQL and no LLM calls; services own the business rules; `Database/` owns all SQL; `ai/` has no FastAPI imports.
- **Minor exception**: `api/ats.py` calls `ai.prompts` directly for the prompt list/save endpoints and catches `LatexCompileError`. This is documented and was left as is, because a pass-through service adds nothing.
- The README's claimed structure matches the code (verified while writing the docs).
- `Database/models.py` dataclasses are **not used** by the app (services use dict rows). They are now documented as schema documentation only.
- `Database/seed_mock_data.py` is a working, documented CLI. Its `--reset` flag deletes **all** applications, including real ones; this is now stated in the docstring.
- Background jobs (`services/job_runner.py`) are module-level dicts. That is correct for one Uvicorn worker but is silently wrong with `--workers > 1`. This is documented in the README and ARCHITECTURE.
- Schema "migrations" are idempotent `CREATE/ALTER ... IF NOT EXISTS` statements run at every start-up. The PostgreSQL and SQLite schemas are two hand-maintained copies that must be kept in sync.
- Paths under `storage/` are relative to the current working directory, so the backend must be started from the repo root (documented; the launcher already does this).

## Unfinished / TODO items found

There are no `TODO` / `FIXME` comments in the code. Unfinished or partial features:

- **Resume Viewer**: fields are editable, but changes are memory-only ("edits stay in memory for this session"). There is no `PUT /api/profile`.
- **`resumes.file_data` (BYTEA)**: a legacy column. It is always written as `NULL` and files live on disk instead.
- **Generated PDF/DOCX files**: `storage/generated_resumes/` files are never deleted, even when a draft is discarded or replaced.
- **Inbox**: emails classified `not_job_related` are stored as `ignored` and never shown in the UI, not even in History.
- **Profile sections**: `ProfilePage` renders a `profiles` section that does not exist in `profile.example.json`.
- **Frontend bundle**: a single ~820 kB chunk (Vite warns); there is no code splitting.

## Recommended, not done

These were left out because each is larger than a local refactor:

1. **Persistent job queue** (a jobs table or RQ/Arq) so jobs survive restarts and multiple workers.
2. **Versioned migrations** (Alembic or numbered SQL files) instead of two hand-synced schema copies in `database.py`.
3. **Connection pooling** for PostgreSQL (`psycopg_pool`) instead of one shared connection used from several threads. Today psycopg serialises access, so it works, but it does not scale.
4. **Configurable project root / storage dir**, so the backend does not depend on the working directory.
5. **`PUT /api/profile`** so the Resume Viewer can save edits.
6. **CI workflow** (GitHub Actions) running the verified commands above.
7. **Route-level code splitting** (`React.lazy`) to shrink the initial bundle.
8. **Cleanup of generated files** when drafts are discarded or replaced.
9. **Gmail via OAuth** instead of an App Password, if this were ever multi-user.
10. **Type-aware frontend linting** (`oxlint` `typeAware`), plus component tests with Testing Library for the larger pages (`GeneratorTab`, `InboxPage`).

## Anything you could not verify

- **Real DeepSeek calls.** No API key was available. All LLM paths are covered with mocks only, so prompt quality and real response shapes were not exercised.
- **Real Gmail / IMAP.** It is exercised against a fake IMAP object only.
- **Tectonic / real LaTeX compilation.** The binary is not in the repo and could not be downloaded here (only package registries are reachable). Compilation, page counting on real output and the PDF preview are verified with mocks. The README install commands follow Tectonic's documented methods but were not executed.
- **PostgreSQL.** No server was available. The SQLite fallback was tested for real; the PostgreSQL paths (including the new rollback) were tested with a mocked connection only.
- **Windows launcher** (`launcher/*.ps1`): not executed (Linux environment). It was reviewed by reading only.
- **Browser UI**: the dev server and production build were verified, but the pages were not clicked through in a browser.
- **Speech-to-text** (Web Speech API): not testable headlessly.
