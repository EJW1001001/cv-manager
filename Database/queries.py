"""All SQL used by the services, written in PostgreSQL syntax.

Placeholders are ``%s``; ``Database`` rewrites them (and ``NOW()`` / ``NULLS LAST``) when
running on the SQLite fallback, so new queries must stick to that common subset.
"""

INSERT_APPLICATION = """

INSERT INTO applications(

company,

job,

status,

date_sent,

resume_id,

job_description,

skills_have,

skills_missing,

ats_score,

keyword_match,

interest_level,

notes,

job_url

)

VALUES(

%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s

)

RETURNING id

"""


INSERT_RESUME = """

INSERT INTO resumes(

filename,

filepath,

file_type,

file_data

)

VALUES(

%s,%s,%s,%s

)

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

WHERE id=%s

"""


DELETE_APPLICATION = """

DELETE FROM applications

WHERE id=%s

"""


DELETE_RESUME = """

DELETE FROM resumes

WHERE id=%s

"""


COUNT_RESUME_REFERENCES = """

SELECT
(SELECT COUNT(*) FROM applications WHERE resume_id=%s)
+ (SELECT COUNT(*) FROM resume_drafts WHERE resume_id=%s) AS total

"""


UPDATE_APPLICATION_RESUME = """

UPDATE applications

SET resume_id=%s

WHERE id=%s

"""


GET_APPLICATION = """

SELECT *

FROM applications

WHERE id=%s

"""


GET_ALL_APPLICATIONS = """

SELECT

applications.*,

resumes.filename AS resume_filename,

resumes.filepath AS resume_filepath,

resumes.file_type AS resume_file_type

FROM applications

LEFT JOIN resumes

ON resumes.id = applications.resume_id

ORDER BY applications.date_sent DESC NULLS LAST

"""


GET_RESUME = """

SELECT *

FROM resumes

WHERE id=%s

"""






INSERT_RESUME_DRAFT = """

INSERT INTO resume_drafts(

job_description, admissibility_percent, resume_json, resume_latex, pdf_path, resume_id

)

VALUES(

%s,%s,%s,%s,%s,%s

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

WHERE id=%s

"""


GET_RESUME_DRAFT = """

SELECT *

FROM resume_drafts

WHERE id=%s

"""


DELETE_RESUME_DRAFT = """

DELETE FROM resume_drafts

WHERE id=%s

"""


INSERT_DRAFT_MESSAGE = """

INSERT INTO resume_draft_messages(draft_id, role, content)

VALUES(%s,%s,%s)

RETURNING id

"""


GET_DRAFT_MESSAGES = """

SELECT *

FROM resume_draft_messages

WHERE draft_id=%s

ORDER BY created_at ASC

"""


INSERT_EMAIL_SUGGESTION = """

INSERT INTO email_suggestions(

message_id, from_address, subject, received_at, snippet, category,
application_id, company, job, suggested_status, interview_date, summary, state

)

VALUES(

%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s

)

ON CONFLICT (message_id) DO NOTHING

"""


GET_PROCESSED_EMAIL_IDS = """

SELECT message_id

FROM email_suggestions

"""


GET_EMAIL_SUGGESTIONS = """

SELECT s.*, a.company AS app_company, a.job AS app_job, a.status AS app_status

FROM email_suggestions s

LEFT JOIN applications a ON a.id = s.application_id

WHERE s.state IN (%s, %s)

ORDER BY s.received_at DESC NULLS LAST, s.id DESC

"""


GET_EMAIL_SUGGESTION = """

SELECT *

FROM email_suggestions

WHERE id=%s

"""


UPDATE_EMAIL_SUGGESTION_STATE = """

UPDATE email_suggestions

SET state=%s, application_id=%s

WHERE id=%s

"""


# ---------------------------------------------------------------------------
# Application expiry and candidate profile
# ---------------------------------------------------------------------------

EXPIRE_STALE_APPLICATIONS = """
UPDATE applications
SET status='Rejected'
WHERE status IN ('In Progress', 'Pending') AND date_sent < %s
"""

GET_PROFILE = "SELECT data FROM profile WHERE id=1"

# ``data`` is TEXT (not JSONB) on both databases because JSONB does not keep key order.
UPSERT_PROFILE = """
INSERT INTO profile(id, data) VALUES(1, %s)
ON CONFLICT (id) DO UPDATE SET data=excluded.data, updated_at=NOW()
"""
