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


GET_TOP_ATS = """

SELECT *

FROM applications

ORDER BY ats_score DESC

LIMIT 10

"""


GET_COMPANIES = """

SELECT

company,

COUNT(*) AS total

FROM applications

GROUP BY company

ORDER BY total DESC

"""


GET_AVERAGE_ATS = """

SELECT AVG(ats_score)

FROM applications

"""


GET_INTERVIEWS = """

SELECT *

FROM applications

WHERE interview = TRUE

ORDER BY interview_date

"""


INSERT_RESUME_DRAFT = """

INSERT INTO resume_drafts(

job_description, admissibility_percent, resume_json, resume_latex, pdf_path, docx_path, resume_id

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

docx_path=%s,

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
