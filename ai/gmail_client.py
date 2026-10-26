import email
import html
import imaplib
import os
import re
from datetime import date, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime

from dotenv import load_dotenv

IMAP_HOST = "imap.gmail.com"
DEFAULT_LOOKBACK_DAYS = 14
MAX_SCANNED_MESSAGES = 300
BODY_CHAR_LIMIT = 2500

# IMAP SINCE needs English month names regardless of the OS locale.
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Cheap pre-filter so only job-looking emails are sent to DeepSeek.
JOB_KEYWORDS = [
    "application", "applying", "applied", "candidate", "candidacy", "interview", "assessment",
    "offer", "position", "role", "opportunity", "hiring", "recruit", "talent", "career",
    "job", "next steps", "thank you for your interest", "unfortunately", "coding challenge",
    "aplicación", "aplicacion", "postulación", "postulacion", "candidatura", "candidato",
    "entrevista", "vacante", "puesto", "oferta", "oportunidad", "reclut", "prueba técnica",
    "lamentablemente", "proceso de selección", "proceso de seleccion", "empleo",
    "workday", "greenhouse", "lever.co", "smartrecruiters", "icims", "taleo", "ashbyhq",
]


class GmailError(Exception):
    pass


def _credentials():
    load_dotenv(override=True)
    address = (os.getenv("GMAIL_ADDRESS") or "").strip()
    # Google shows app passwords as "abcd efgh ijkl mnop"; spaces are not part of it.
    password = (os.getenv("GMAIL_APP_PASSWORD") or "").replace(" ", "").strip()
    return address, password


def lookback_days():
    load_dotenv(override=True)
    try:
        return max(1, int(os.getenv("GMAIL_LOOKBACK_DAYS", DEFAULT_LOOKBACK_DAYS)))
    except ValueError:
        return DEFAULT_LOOKBACK_DAYS


def status():
    address, password = _credentials()
    return {"configured": bool(address and password), "address": address, "lookback_days": lookback_days()}


def _decode(value):
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _html_to_text(markup):
    markup = re.sub(r"(?is)<(script|style).*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", markup)
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n\n", text)).strip()


def _body_text(message):
    plain, rich = None, None
    for part in message.walk() if message.is_multipart() else [message]:
        if part.get_content_maintype() == "multipart" or part.get_filename():
            continue
        content_type = part.get_content_type()
        if content_type not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
            text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if content_type == "text/plain" and plain is None:
            plain = text
        elif content_type == "text/html" and rich is None:
            rich = text
    text = plain if plain and plain.strip() else _html_to_text(rich or "")
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:BODY_CHAR_LIMIT]


def _received_at(raw_date):
    try:
        parsed = parsedate_to_datetime(raw_date)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed.replace(microsecond=0)


def _looks_job_related(sender, subject, company_names):
    haystack = f"{sender} {subject}".lower()
    if any(keyword in haystack for keyword in JOB_KEYWORDS):
        return True
    return any(name in haystack for name in company_names)


def fetch_job_emails(company_names, skip_message_ids, days=None, max_candidates=40):
    """Return recent INBOX emails that look job-related and were not processed yet.

    Opens the mailbox read-only and uses BODY.PEEK, so nothing is marked as read.
    """
    address, password = _credentials()
    if not (address and password):
        raise GmailError("Gmail is not configured. Add GMAIL_ADDRESS and GMAIL_APP_PASSWORD to the .env file.")

    since = date.today() - timedelta(days=days or lookback_days())
    since_text = f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}"
    names = [name.lower() for name in company_names if name and len(name) >= 3]

    try:
        connection = imaplib.IMAP4_SSL(IMAP_HOST)
    except OSError as error:
        raise GmailError(f"Could not reach Gmail ({IMAP_HOST}): {error}") from error

    try:
        try:
            connection.login(address, password)
        except imaplib.IMAP4.error as error:
            raise GmailError(
                "Gmail rejected the login. Check GMAIL_ADDRESS and that GMAIL_APP_PASSWORD is an "
                "App Password (not your normal password)."
            ) from error

        connection.select("INBOX", readonly=True)
        _, data = connection.search(None, f"(SINCE {since_text})")
        ids = (data[0] or b"").split()[-MAX_SCANNED_MESSAGES:]
        if not ids:
            return {"scanned": 0, "emails": []}

        _, header_data = connection.fetch(
            b",".join(ids), "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID FROM SUBJECT DATE)])"
        )
        candidates = []
        for item in header_data:
            if not isinstance(item, tuple):
                continue
            imap_id = item[0].split()[0]
            headers = email.message_from_bytes(item[1])
            message_id = (headers.get("Message-ID") or "").strip() or f"imap-{imap_id.decode()}-{headers.get('Date', '')}"
            if message_id in skip_message_ids:
                continue
            sender = _decode(headers.get("From"))
            subject = _decode(headers.get("Subject"))
            if _looks_job_related(sender, subject, names):
                candidates.append((imap_id, message_id, sender, subject, headers.get("Date")))

        # Newest first, bounded so one sync never sends a huge batch to DeepSeek.
        candidates = candidates[::-1][:max_candidates]

        emails = []
        for imap_id, message_id, sender, subject, raw_date in candidates:
            _, body_data = connection.fetch(imap_id, "(BODY.PEEK[])")
            raw = next((part[1] for part in body_data if isinstance(part, tuple)), b"")
            message = email.message_from_bytes(raw)
            name, from_address = parseaddr(sender)
            emails.append({
                "message_id": message_id,
                "from": f"{name} <{from_address}>" if name else from_address,
                "subject": subject,
                "received_at": _received_at(raw_date),
                "body": _body_text(message),
            })
        return {"scanned": len(ids), "emails": emails}
    finally:
        try:
            connection.logout()
        except Exception:
            pass


def format_received_at(value):
    return value.strftime("%Y-%m-%d %H:%M:%S") if isinstance(value, datetime) else None
