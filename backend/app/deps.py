"""FastAPI dependencies: the shared database and the authenticated user."""

from typing import Any

from fastapi import Depends, HTTPException, Request

from Database.database import Database

from . import config
from .services import auth_service

_db_instance: Database | None = None

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_db() -> Database:
    """Return the process-wide :class:`Database`, connecting lazily on first use.

    A single shared connection is enough for one worker process; SQLite access is
    serialised by a lock inside ``Database``. Tests override this dependency.
    """
    global _db_instance
    if _db_instance is None:
        database = Database()
        # Finish adopting pre-login data if an earlier attempt was interrupted.
        auth_service.recover_legacy_adoption(database)
        _db_instance = database
    return _db_instance


def client_ip(request: Request) -> str:
    """Address used for login throttling.

    Behind a reverse proxy the peer is the proxy itself, which would put every user in one
    throttling bucket. With ``TRUST_PROXY_HEADERS=1`` the *last* ``X-Forwarded-For`` entry
    (the one the nearest trusted proxy appended; earlier ones are client-controlled) is used.
    Leave it off when the app is reachable directly, or the header could be forged.
    """
    if config.trust_proxy_headers():
        forwarded = request.headers.get("x-forwarded-for", "")
        last = forwarded.rsplit(",", 1)[-1].strip()
        if last:
            return last[:64]
    return request.client.host if request.client else "unknown"


def current_session(request: Request, db=Depends(get_db)) -> auth_service.ResolvedSession:
    """Resolve the session cookie, or 401. Cookie-authenticated writes also need CSRF.

    Raises:
        HTTPException: 401 ``not_authenticated`` without a valid session; 403 ``csrf_failed``
            when a POST/PUT/PATCH/DELETE lacks an ``X-CSRF-Token`` equal to the ``cvm_csrf`` cookie.
    """
    session = auth_service.resolve_session(db, request.cookies.get(config.SESSION_COOKIE))
    if session is None:
        raise HTTPException(status_code=401, detail="not_authenticated")

    if request.method not in SAFE_METHODS:
        header = request.headers.get(config.CSRF_HEADER, "")
        cookie = request.cookies.get(config.CSRF_COOKIE, "")
        expected = auth_service.csrf_token_for(session.token)
        if not (
            header
            and auth_service.constant_time_equals(header, cookie)
            and auth_service.constant_time_equals(header, expected)
        ):
            raise HTTPException(status_code=403, detail="csrf_failed")
    return session


def current_user(session: auth_service.ResolvedSession = Depends(current_session)) -> dict[str, Any]:
    """The signed-in user (``id``, ``email``, ``display_name``, ``created_at``)."""
    return session.user
