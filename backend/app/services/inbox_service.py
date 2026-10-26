from datetime import date

from Database.queries import (
    GET_ALL_APPLICATIONS,
    GET_EMAIL_SUGGESTION,
    GET_EMAIL_SUGGESTIONS,
    GET_PROCESSED_EMAIL_IDS,
    INSERT_EMAIL_SUGGESTION,
    UPDATE_EMAIL_SUGGESTION_STATE,
)
from ai import deepseek_client, gmail_client

from ..schemas.application import ApplicationCreate, ApplicationUpdate
from . import application_service

APPLICATION_STATUSES = ["In Progress", "Interview", "Accepted", "Rejected", "Pending"]
CATEGORIES = {
    "application_received", "interview", "assessment", "rejection", "offer",
    "recruiter_outreach", "other_update", "not_job_related",
}
CLASSIFY_BATCH_SIZE = 8
SNIPPET_LENGTH = 400

STATE_FILTERS = {
    "pending": ("pending", "pending"),
    "history": ("accepted", "dismissed"),
}


def get_status():
    return gmail_client.status()


def _parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def _clean_result(result, emails, application_ids):
    try:
        index = int(result.get("email_index"))
    except (TypeError, ValueError):
        return None
    if not 0 <= index < len(emails):
        return None

    category = result.get("category") if result.get("category") in CATEGORIES else "other_update"
    if not result.get("is_job_related", True):
        category = "not_job_related"

    application_id = result.get("application_id")
    if application_id not in application_ids:
        application_id = None

    suggested_status = result.get("suggested_status")
    if suggested_status not in APPLICATION_STATUSES:
        suggested_status = None

    return index, {
        "category": category,
        "application_id": application_id,
        "company": str(result.get("company") or "")[:200],
        "job": str(result.get("job") or "")[:200],
        "suggested_status": suggested_status,
        "interview_date": _parse_date(result.get("interview_date")),
        "summary": str(result.get("summary") or "")[:1000],
    }


def sync_inbox(db):
    applications = db.fetch_all(GET_ALL_APPLICATIONS)
    processed = {row["message_id"] for row in db.fetch_all(GET_PROCESSED_EMAIL_IDS)}

    fetched = gmail_client.fetch_job_emails(
        company_names=[app["company"] for app in applications],
        skip_message_ids=processed,
    )
    emails = fetched["emails"]

    application_list = [
        {"id": app["id"], "company": app["company"], "job": app["job"], "status": app["status"]}
        for app in applications
    ]
    application_ids = {app["id"] for app in applications}

    new_suggestions = 0
    ignored = 0
    for start in range(0, len(emails), CLASSIFY_BATCH_SIZE):
        batch = emails[start:start + CLASSIFY_BATCH_SIZE]
        results = deepseek_client.classify_emails(batch, application_list, APPLICATION_STATUSES)

        for result in results:
            cleaned = _clean_result(result, batch, application_ids)
            if cleaned is None:
                continue
            index, fields = cleaned
            item = batch[index]
            # Non-job emails are stored as "ignored" so they are never sent to DeepSeek again.
            state = "ignored" if fields["category"] == "not_job_related" else "pending"
            db.execute(
                INSERT_EMAIL_SUGGESTION,
                (
                    item["message_id"],
                    item["from"],
                    item["subject"],
                    gmail_client.format_received_at(item["received_at"]),
                    item["body"][:SNIPPET_LENGTH],
                    fields["category"],
                    fields["application_id"],
                    fields["company"],
                    fields["job"],
                    fields["suggested_status"],
                    fields["interview_date"],
                    fields["summary"],
                    state,
                ),
            )
            if state == "pending":
                new_suggestions += 1
            else:
                ignored += 1

    return {
        "scanned": fetched["scanned"],
        "analyzed": len(emails),
        "new_suggestions": new_suggestions,
        "ignored": ignored,
    }


def list_suggestions(db, view):
    return db.fetch_all(GET_EMAIL_SUGGESTIONS, STATE_FILTERS[view])


def _email_note(suggestion):
    received = suggestion.get("received_at")
    day = received.strftime("%Y-%m-%d") if hasattr(received, "strftime") else date.today().isoformat()
    return f"[Email {day}] {suggestion['subject']} — {suggestion['summary']}".strip()


def accept_suggestion(db, suggestion_id, application_id=None, status=None, create_new=False):
    suggestion = db.fetch_one(GET_EMAIL_SUGGESTION, (suggestion_id,))
    if not suggestion:
        raise LookupError("Suggestion not found")
    if suggestion["state"] != "pending":
        raise ValueError("This suggestion was already handled.")

    status = status if status in APPLICATION_STATUSES else suggestion["suggested_status"]
    interview_date = suggestion.get("interview_date")
    note = _email_note(suggestion)

    if create_new or (application_id is None and suggestion["application_id"] is None):
        created = application_service.create_application(
            db,
            ApplicationCreate(
                company=suggestion["company"] or "Unknown company",
                job=suggestion["job"] or "Unknown position",
                status=status or "In Progress",
                notes=note,
            ),
        )
        target_id = created["id"]
        if interview_date:
            _apply_changes(db, target_id, None, interview_date, None)
    else:
        target_id = application_id if application_id is not None else suggestion["application_id"]
        if not _apply_changes(db, target_id, status, interview_date, note):
            raise LookupError("The matched application no longer exists.")

    db.execute(UPDATE_EMAIL_SUGGESTION_STATE, ("accepted", target_id, suggestion_id))
    return target_id


def _apply_changes(db, application_id, status, interview_date, note):
    application = application_service.get_application(db, application_id)
    if not application:
        return False

    fields = {name: application.get(name) for name in ApplicationUpdate.model_fields}
    if status:
        fields["status"] = status
        if status in ("Rejected", "Accepted") and not fields["date_closed"]:
            fields["date_closed"] = date.today()
    if interview_date:
        fields["interview"] = True
        fields["interview_date"] = interview_date
    if note:
        fields["notes"] = f"{fields['notes']}\n{note}".strip() if fields["notes"] else note

    application_service.update_application(db, application_id, ApplicationUpdate(**fields))
    return True


def dismiss_suggestion(db, suggestion_id):
    suggestion = db.fetch_one(GET_EMAIL_SUGGESTION, (suggestion_id,))
    if not suggestion:
        raise LookupError("Suggestion not found")
    db.execute(UPDATE_EMAIL_SUGGESTION_STATE, ("dismissed", suggestion["application_id"], suggestion_id))
