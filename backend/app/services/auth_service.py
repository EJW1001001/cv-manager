"""Accounts, sessions and login throttling.

Sessions are opaque: the browser holds ``<random token>.<HMAC signature>`` in the
``cvm_session`` cookie and the database holds only the SHA-256 of the token, so a leaked
database cannot be replayed as cookies. The signature (keyed with ``SECRET_KEY``) lets the
server drop forged cookies without a database lookup. The CSRF token is derived from the
session token with the same key, so it needs no extra storage (double-submit cookie).

Passwords use ``hashlib.scrypt`` (standard library). The cost parameters are stored in
each hash, so they can be raised later without invalidating existing passwords.
"""

import base64
import hashlib
import hmac
import logging
import math
import re
import secrets
import shutil
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from Database.database import INTEGRITY_ERRORS
from Database.queries import (
    ADOPT_APPLICATIONS,
    ADOPT_EMAIL_SUGGESTIONS,
    ADOPT_PROFILE,
    ADOPT_RESUME_DRAFTS,
    ADOPT_RESUMES,
    COUNT_ORPHAN_ROWS,
    COUNT_USERS,
    DELETE_EXPIRED_SESSIONS,
    DELETE_SESSION,
    DELETE_USER_SESSIONS_EXCEPT,
    GET_FIRST_USER_ID,
    GET_SESSION_USER,
    GET_USER_BY_EMAIL,
    GET_USER_BY_ID,
    GET_USER_DRAFT_PATHS,
    GET_USER_RESUME_PATHS,
    INSERT_SESSION,
    INSERT_USER,
    UPDATE_DRAFT_PDF_PATH,
    UPDATE_RESUME_PATH,
    UPDATE_USER_PASSWORD,
)

from .. import config
from . import user_storage

logger = logging.getLogger("uvicorn.error")

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 256
MAX_EMAIL_LENGTH = 254
MAX_DISPLAY_NAME_LENGTH = 100
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_KEY_LENGTH = 32
SCRYPT_MAX_MEMORY = 128 * 1024 * 1024

LOGIN_MAX_FAILURES_PER_ACCOUNT = 5
LOGIN_MAX_FAILURES_PER_IP = 30
LOGIN_WINDOW_SECONDS = 15 * 60
REGISTER_MAX_PER_IP = 20


class AuthError(Exception):
    """A failure with a stable machine-readable ``code`` (the API's ``detail``)."""

    def __init__(self, code: str, status_code: int, retry_after: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.retry_after = retry_after


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def hash_password(password: str) -> str:
    """Return ``scrypt$N$r$p$salt$hash`` for ``password`` (random 16-byte salt)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P,
        dklen=SCRYPT_KEY_LENGTH, maxmem=SCRYPT_MAX_MEMORY,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of ``password`` against a stored hash; ``False`` if malformed."""
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        expected_bytes = base64.b64decode(expected)
        digest = hashlib.scrypt(
            password.encode("utf-8"), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
            dklen=len(expected_bytes), maxmem=SCRYPT_MAX_MEMORY,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected_bytes)


_dummy_hash: str | None = None


def _burn_password_time(password: str) -> None:
    """Hash once against a throw-away value so unknown emails cost the same as known ones."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = hash_password("not-a-real-password")
    verify_password(password, _dummy_hash)


def validate_password(password: str, email: str | None = None) -> None:
    """Raise ``AuthError("weak_password")`` unless the password meets the policy."""
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH or not password.strip():
        raise AuthError("weak_password", 400)
    if email and password.lower() == email.lower():
        raise AuthError("weak_password", 400)


def normalize_email(email: str) -> str:
    """Lower-case and trim an email; raise ``AuthError("invalid_email")`` if it is not one."""
    cleaned = (email or "").strip().lower()
    if len(cleaned) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.match(cleaned):
        raise AuthError("invalid_email", 400)
    return cleaned


# ---------------------------------------------------------------------------
# Login throttling (in memory: the app runs a single worker)
# ---------------------------------------------------------------------------


class LoginRateLimiter:
    """Sliding-window limiter on failed logins, per (IP, email) and per IP.

    State is in memory, which matches the documented single-worker deployment; with several
    workers each would keep its own counters (move this to the database or Redis then).
    """

    def __init__(
        self,
        max_per_account: int = LOGIN_MAX_FAILURES_PER_ACCOUNT,
        max_per_ip: int = LOGIN_MAX_FAILURES_PER_IP,
        window_seconds: int = LOGIN_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_per_account = max_per_account
        self.max_per_ip = max_per_ip
        self.window = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._failures: dict[tuple, deque[float]] = {}

    def _recent(self, key: tuple, now: float) -> deque[float]:
        entries = self._failures.get(key)
        if entries is None:
            return deque()
        while entries and now - entries[0] >= self.window:
            entries.popleft()
        if not entries:
            del self._failures[key]
            return deque()
        return entries

    def check(self, ip: str, email: str) -> None:
        """Raise ``AuthError("rate_limited", 429)`` when this IP/account is locked out."""
        now = self._clock()
        with self._lock:
            for key, limit in ((("acct", ip, email), self.max_per_account), (("ip", ip), self.max_per_ip)):
                entries = self._recent(key, now)
                if len(entries) >= limit:
                    wait = max(1, math.ceil(entries[0] + self.window - now))
                    raise AuthError("rate_limited", 429, retry_after=wait)

    def record_failure(self, ip: str, email: str) -> None:
        now = self._clock()
        with self._lock:
            for key in (("acct", ip, email), ("ip", ip)):
                self._failures.setdefault(key, deque()).append(now)
            if len(self._failures) > 20000:  # bound memory under a spray of random emails
                for key in list(self._failures):
                    self._recent(key, now)

    def record_success(self, ip: str, email: str) -> None:
        with self._lock:
            self._failures.pop(("acct", ip, email), None)

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()


login_limiter = LoginRateLimiter()
password_limiter = LoginRateLimiter(max_per_account=5, max_per_ip=30)
# Sign-ups per IP (every attempt counts): limits account spam, the scrypt cost it forces on the
# server, and bulk probing of which emails are registered (``email_taken``).
register_limiter = LoginRateLimiter(max_per_account=REGISTER_MAX_PER_IP, max_per_ip=REGISTER_MAX_PER_IP)

# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionCookies:
    """What the router must put in cookies after a successful login/registration."""

    session_value: str
    csrf_value: str
    max_age: int


@dataclass(frozen=True)
class ResolvedSession:
    user: dict[str, Any]
    token: str


def _now() -> datetime:
    """Naive UTC timestamp without microseconds (same text format on both databases)."""
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _signature(token: str) -> str:
    return hmac.new(config.secret_key(), token.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def csrf_token_for(token: str) -> str:
    """CSRF token bound to one session (the value of the ``cvm_csrf`` cookie)."""
    return hmac.new(config.secret_key(), b"csrf:" + token.encode("utf-8"), hashlib.sha256).hexdigest()


def constant_time_equals(first: str, second: str) -> bool:
    """Constant-time string comparison that never raises.

    ``hmac.compare_digest`` raises ``TypeError`` on ``str`` arguments with non-ASCII
    characters, which an attacker controls (cookie and header values); comparing the UTF-8
    bytes avoids turning that into an HTTP 500.
    """
    return hmac.compare_digest(first.encode("utf-8", "surrogatepass"), second.encode("utf-8", "surrogatepass"))


def _token_from_cookie(value: str | None) -> str | None:
    if not value or "." not in value:
        return None
    token, _, signature = value.rpartition(".")
    if not token or not constant_time_equals(signature, _signature(token)):
        return None
    return token


def start_session(db, user_id: int) -> SessionCookies:
    """Create a session row for ``user_id`` and return the cookie values to send."""
    now = _now()
    db.execute(DELETE_EXPIRED_SESSIONS, (now,))
    ttl = timedelta(hours=config.session_ttl_hours())
    token = secrets.token_urlsafe(32)
    db.execute(INSERT_SESSION, (_token_hash(token), user_id, now, now + ttl))
    return SessionCookies(
        session_value=f"{token}.{_signature(token)}",
        csrf_value=csrf_token_for(token),
        max_age=int(ttl.total_seconds()),
    )


def resolve_session(db, cookie_value: str | None) -> ResolvedSession | None:
    """Return the user behind a session cookie, or ``None`` (missing, forged or expired)."""
    token = _token_from_cookie(cookie_value)
    if token is None:
        return None
    user = db.fetch_one(GET_SESSION_USER, (_token_hash(token), _now()))
    return ResolvedSession(user=user, token=token) if user else None


def end_session(db, cookie_value: str | None) -> None:
    """Delete the session behind ``cookie_value`` (no-op if it is not valid)."""
    token = _token_from_cookie(cookie_value)
    if token is not None:
        db.execute(DELETE_SESSION, (_token_hash(token),))


# ---------------------------------------------------------------------------
# Register / login / change password
# ---------------------------------------------------------------------------

_register_lock = threading.Lock()


def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "display_name": row.get("display_name"),
        "created_at": row["created_at"],
    }


def register(
    db, email: str, password: str, display_name: str | None = None, ip: str | None = None
) -> dict[str, Any]:
    """Create an account. The very first account also adopts the pre-login data.

    Args:
        ip: Client address for sign-up throttling (``None`` for internal callers and tests).

    Raises:
        AuthError: ``registration_disabled`` (403), ``rate_limited`` (429),
            ``invalid_email`` / ``weak_password`` (400) or ``email_taken`` (409).
    """
    if not config.allow_registration():
        raise AuthError("registration_disabled", 403)
    if ip is not None:
        register_limiter.check(ip, "register")
        register_limiter.record_failure(ip, "register")
    email = normalize_email(email)
    validate_password(password, email)
    name = (display_name or "").strip()[:MAX_DISPLAY_NAME_LENGTH] or None
    password_hash = hash_password(password)

    with _register_lock:
        if db.fetch_one(GET_USER_BY_EMAIL, (email,)):
            raise AuthError("email_taken", 409)
        is_first_user = db.fetch_one(COUNT_USERS)["total"] == 0
        try:
            created = db.execute_returning(INSERT_USER, (email, password_hash, name))
        except INTEGRITY_ERRORS as error:
            raise AuthError("email_taken", 409) from error
        if is_first_user:
            adopt_legacy_data(db, created["id"])
    return _public_user(db.fetch_one(GET_USER_BY_ID, (created["id"],)))


def login(db, email: str, password: str, ip: str) -> tuple[dict[str, Any], SessionCookies]:
    """Check credentials and open a session.

    The same ``invalid_credentials`` error is returned for an unknown email and a wrong
    password, and both take about the same time, so accounts cannot be enumerated.

    Raises:
        AuthError: ``rate_limited`` (429, with ``retry_after``) or ``invalid_credentials`` (401).
    """
    key_email = (email or "").strip().lower()[:MAX_EMAIL_LENGTH]
    login_limiter.check(ip, key_email)

    row = db.fetch_one(GET_USER_BY_EMAIL, (key_email,))
    if row is None:
        _burn_password_time(password or "")
        valid = False
    else:
        valid = verify_password(password or "", row["password_hash"])
    if not valid:
        login_limiter.record_failure(ip, key_email)
        raise AuthError("invalid_credentials", 401)

    login_limiter.record_success(ip, key_email)
    return _public_user(row), start_session(db, row["id"])


def change_password(db, user_id: int, session_token: str, current: str, new: str, ip: str) -> None:
    """Change the password and sign out every other session of the user.

    Raises:
        AuthError: ``rate_limited`` (429), ``invalid_credentials`` (401: wrong current
            password) or ``weak_password`` (400).
    """
    limiter_key = f"user:{user_id}"
    password_limiter.check(ip, limiter_key)
    row = db.fetch_one(GET_USER_BY_ID, (user_id,))
    if row is None or not verify_password(current or "", row["password_hash"]):
        password_limiter.record_failure(ip, limiter_key)
        raise AuthError("invalid_credentials", 401)
    validate_password(new, row["email"])
    password_limiter.record_success(ip, limiter_key)
    db.execute(UPDATE_USER_PASSWORD, (hash_password(new), user_id))
    db.execute(DELETE_USER_SESSIONS_EXCEPT, (user_id, _token_hash(session_token)))


# ---------------------------------------------------------------------------
# Adoption of the pre-login single-user data
# ---------------------------------------------------------------------------

# Personal files that used to live directly under storage/.
_LEGACY_FILES = ("profile.json", "base_document.tex", "characteristics_document.md", "prompts.json")


def _move_if_absent(source: Path, destination: Path) -> bool:
    """Move ``source`` to ``destination`` unless it is missing or the target already exists."""
    if not source.is_file() or destination.exists():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))
    return True


def _adopt_stored_paths(db, user_id: int, select_sql: str, update_sql: str, column: str) -> None:
    """Repoint files stored under ``storage/resumes`` into the user's folder."""
    legacy_dir = (user_storage.STORAGE_ROOT / "resumes").resolve()
    for row in db.fetch_all(select_sql, (user_id,)):
        old = Path(row[column])
        try:
            in_legacy_dir = old.resolve().is_relative_to(legacy_dir)
        except (OSError, ValueError):
            in_legacy_dir = False
        if not in_legacy_dir:
            continue
        new = user_storage.resumes_dir(user_id) / old.name
        _move_if_absent(old, new)
        db.execute(update_sql, (str(new), row["id"], user_id))


def adopt_legacy_data(db, user_id: int) -> None:
    """Give ``user_id`` every row and personal file that predates multi-user support.

    Idempotent: only rows with ``user_id IS NULL`` change and files are moved only when the
    destination is free, so it can be re-run after an interrupted attempt without losing data.
    """
    for statement in (
        ADOPT_PROFILE, ADOPT_RESUMES, ADOPT_APPLICATIONS, ADOPT_RESUME_DRAFTS, ADOPT_EMAIL_SUGGESTIONS,
    ):
        db.execute(statement, (user_id,))

    target = user_storage.user_dir(user_id)
    for name in _LEGACY_FILES:
        _move_if_absent(user_storage.STORAGE_ROOT / name, target / name)
    _adopt_stored_paths(db, user_id, GET_USER_RESUME_PATHS, UPDATE_RESUME_PATH, "filepath")
    _adopt_stored_paths(db, user_id, GET_USER_DRAFT_PATHS, UPDATE_DRAFT_PDF_PATH, "pdf_path")
    logger.info("Adopted pre-login data for user %s", user_id)


def recover_legacy_adoption(db) -> None:
    """At start-up, finish an adoption that was interrupted (rows left without an owner)."""
    first = db.fetch_one(GET_FIRST_USER_ID)
    if first and first["id"] is not None and db.fetch_one(COUNT_ORPHAN_ROWS)["total"]:
        adopt_legacy_data(db, first["id"])
