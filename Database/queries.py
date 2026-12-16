"""All SQL used by the services, written in PostgreSQL syntax.

Placeholders are ``%s``; ``Database`` rewrites them (and ``NOW()`` / ``NULLS LAST``) when
running on the SQLite fallback, so new queries must stick to that common subset.

Multi-user rule: every query on a domain table (applications, resumes, drafts, profile,
email suggestions) filters by ``user_id``, so one user can never read or change another's
rows. When adding a query, add the ``user_id`` condition first and test it (see
``tests/test_isolation.py``).
"""

# ---------------------------------------------------------------------------
# Users and sessions
# ---------------------------------------------------------------------------

INSERT_USER = """
INSERT INTO users(email, password_hash, display_name)
VALUES(%s,%s,%s)
RETURNING id
"""

GET_USER_BY_EMAIL = "SELECT * FROM users WHERE email=%s"

GET_USER_BY_ID = "SELECT * FROM users WHERE id=%s"

COUNT_USERS = "SELECT COUNT(*) AS total FROM users"

GET_FIRST_USER_ID = "SELECT MIN(id) AS id FROM users"

UPDATE_USER_PASSWORD = "UPDATE users SET password_hash=%s WHERE id=%s"

INSERT_SESSION = """
INSERT INTO sessions(token_hash, user_id, created_at, expires_at)
VALUES(%s,%s,%s,%s)
"""

# Joins the user so one query authenticates a request. Expired sessions never match.
GET_SESSION_USER = """
SELECT users.id, users.email, users.display_name, users.created_at
FROM sessions
JOIN users ON users.id = sessions.user_id
WHERE sessions.token_hash=%s AND sessions.expires_at > %s
"""

DELETE_SESSION = "DELETE FROM sessions WHERE token_hash=%s"

DELETE_USER_SESSIONS_EXCEPT = "DELETE FROM sessions WHERE user_id=%s AND token_hash<>%s"

DELETE_EXPIRED_SESSIONS = "DELETE FROM sessions WHERE expires_at <= %s"

# Adoption of the pre-login single-user data by the first registered user.
ADOPT_PROFILE = "UPDATE profile SET user_id=%s WHERE user_id IS NULL"
ADOPT_RESUMES = "UPDATE resumes SET user_id=%s WHERE user_id IS NULL"
ADOPT_APPLICATIONS = "UPDATE applications SET user_id=%s WHERE user_id IS NULL"
ADOPT_RESUME_DRAFTS = "UPDATE resume_drafts SET user_id=%s WHERE user_id IS NULL"
ADOPT_EMAIL_SUGGESTIONS = "UPDATE email_suggestions SET user_id=%s WHERE user_id IS NULL"

COUNT_ORPHAN_ROWS = """
SELECT
(SELECT COUNT(*) FROM profile WHERE user_id IS NULL)
+ (SELECT COUNT(*) FROM resumes WHERE user_id IS NULL)
+ (SELECT COUNT(*) FROM applications WHERE user_id IS NULL)
+ (SELECT COUNT(*) FROM resume_drafts WHERE user_id IS NULL)
+ (SELECT COUNT(*) FROM email_suggestions WHERE user_id IS NULL) AS total
"""

GET_USER_RESUME_PATHS = "SELECT id, filepath FROM resumes WHERE user_id=%s AND filepath<>''"

UPDATE_RESUME_PATH = "UPDATE resumes SET filepath=%s WHERE id=%s AND user_id=%s"

GET_USER_DRAFT_PATHS = "SELECT id, pdf_path FROM resume_drafts WHERE user_id=%s AND pdf_path<>''"

UPDATE_DRAFT_PDF_PATH = "UPDATE resume_drafts SET pdf_path=%s WHERE id=%s AND user_id=%s"

# ---------------------------------------------------------------------------
# Applications and resumes
# ---------------------------------------------------------------------------

INSERT_APPLICATION = """
INSERT INTO applications(
user_id, company, job, status, date_sent, resume_id, job_description, skills_have,
skills_missing, ats_score, keyword_match, interest_level, notes, job_url
)
VALUES(
%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
)
RETURNING id
"""

INSERT_RESUME = """
INSERT INTO resumes(user_id, filename, filepath, file_type, file_data)
VALUES(%s,%s,%s,%s,%s)
RETURNING id
"""

UPDATE_APPLICATION = """
UPDATE applications
SET
company=%s,
job=%s,
status=%s,
date_sent=%s,
date_closed=%s,
resume_id=%s,
job_description=%s,
skills_have=%s,
skills_missing=%s,
ats_score=%s,
keyword_match=%s,
interest_level=%s,
interview=%s,
interview_date=%s,
interview_description=%s,
notes=%s,
job_url=%s
WHERE id=%s AND user_id=%s
"""

DELETE_APPLICATION = "DELETE FROM applications WHERE id=%s AND user_id=%s"

DELETE_RESUME = "DELETE FROM resumes WHERE id=%s AND user_id=%s"

COUNT_RESUME_REFERENCES = """
SELECT
(SELECT COUNT(*) FROM applications WHERE resume_id=%s AND user_id=%s)
+ (SELECT COUNT(*) FROM resume_drafts WHERE resume_id=%s AND user_id=%s) AS total
"""

UPDATE_APPLICATION_RESUME = "UPDATE applications SET resume_id=%s WHERE id=%s AND user_id=%s"

GET_APPLICATION = "SELECT * FROM applications WHERE id=%s AND user_id=%s"

GET_ALL_APPLICATIONS = """
SELECT
applications.*,
resumes.filename AS resume_filename,
resumes.filepath AS resume_filepath,
resumes.file_type AS resume_file_type
FROM applications
LEFT JOIN resumes
ON resumes.id = applications.resume_id AND resumes.user_id = applications.user_id
WHERE applications.user_id=%s
ORDER BY applications.date_sent DESC NULLS LAST
"""

GET_RESUME = "SELECT * FROM resumes WHERE id=%s AND user_id=%s"

# ---------------------------------------------------------------------------
# Resume drafts (the Resume Generator)
# ---------------------------------------------------------------------------

INSERT_RESUME_DRAFT = """
INSERT INTO resume_drafts(
user_id, job_description, admissibility_percent, resume_json, resume_latex, pdf_path, resume_id
)
VALUES(
%s,%s,%s,%s,%s,%s,%s
)
RETURNING id
"""

UPDATE_RESUME_DRAFT = """
UPDATE resume_drafts
SET
job_description=%s,
admissibility_percent=%s,
resume_json=%s,
resume_latex=%s,
pdf_path=%s,
resume_id=%s,
updated_at=NOW()
WHERE id=%s AND user_id=%s
"""

GET_RESUME_DRAFT = "SELECT * FROM resume_drafts WHERE id=%s AND user_id=%s"

DELETE_RESUME_DRAFT = "DELETE FROM resume_drafts WHERE id=%s AND user_id=%s"

# Messages hang off a draft; the service checks draft ownership first, and the inserts
# below re-check it so a message can never be attached to someone else's draft.
INSERT_DRAFT_MESSAGE = """
INSERT INTO resume_draft_messages(draft_id, role, content)
SELECT id, %s, %s FROM resume_drafts WHERE id=%s AND user_id=%s
"""

GET_DRAFT_MESSAGES = """
SELECT resume_draft_messages.*
FROM resume_draft_messages
JOIN resume_drafts ON resume_drafts.id = resume_draft_messages.draft_id
WHERE resume_draft_messages.draft_id=%s AND resume_drafts.user_id=%s
ORDER BY resume_draft_messages.created_at ASC, resume_draft_messages.id ASC
"""

# ---------------------------------------------------------------------------
# Inbox (email suggestions)
# ---------------------------------------------------------------------------

INSERT_EMAIL_SUGGESTION = """
INSERT INTO email_suggestions(
user_id, message_id, from_address, subject, received_at, snippet, category,
application_id, company, job, suggested_status, interview_date, summary, state
)
VALUES(
%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
)
ON CONFLICT (message_id) DO NOTHING
"""

GET_PROCESSED_EMAIL_IDS = "SELECT message_id FROM email_suggestions WHERE user_id=%s"

GET_EMAIL_SUGGESTIONS = """
SELECT s.*, a.company AS app_company, a.job AS app_job, a.status AS app_status
FROM email_suggestions s
LEFT JOIN applications a ON a.id = s.application_id AND a.user_id = s.user_id
WHERE s.user_id=%s AND s.state IN (%s, %s)
ORDER BY s.received_at DESC NULLS LAST, s.id DESC
"""

GET_EMAIL_SUGGESTION = "SELECT * FROM email_suggestions WHERE id=%s AND user_id=%s"

UPDATE_EMAIL_SUGGESTION_STATE = """
UPDATE email_suggestions
SET state=%s, application_id=%s
WHERE id=%s AND user_id=%s
"""

# ---------------------------------------------------------------------------
# Application expiry and candidate profile
# ---------------------------------------------------------------------------

EXPIRE_STALE_APPLICATIONS = """
UPDATE applications
SET status='Rejected'
WHERE user_id=%s AND status IN ('In Progress', 'Pending') AND date_sent < %s
"""

GET_PROFILE = "SELECT data FROM profile WHERE user_id=%s"

# ``data`` is TEXT (not JSONB) on both databases because JSONB does not keep key order.
# ``id`` is the legacy singleton key (the old table had no serial), so a new row takes the
# next free id; the unique index on ``user_id`` is the real conflict target.
UPSERT_PROFILE = """
INSERT INTO profile(id, user_id, data)
VALUES((SELECT COALESCE(MAX(id), 0) + 1 FROM profile), %s, %s)
ON CONFLICT (user_id) DO UPDATE SET data=excluded.data, updated_at=NOW()
"""
