"""Runtime settings read from the environment (``.env`` is loaded by ``Database``/``main``).

Values are read on every call instead of at import time so tests can change them with
``monkeypatch.setenv`` and so a typo in ``.env`` fails when the app starts, not later.
"""

import logging
import os
import secrets

logger = logging.getLogger("uvicorn.error")

SESSION_COOKIE = "cvm_session"
CSRF_COOKIE = "cvm_csrf"
CSRF_HEADER = "X-CSRF-Token"

DEFAULT_SESSION_TTL_HOURS = 168
MIN_PRODUCTION_SECRET_LENGTH = 32
# Values people copy from examples; never acceptable as a real secret.
PLACEHOLDER_SECRETS = {"change-me", "changeme", "your-secret-key-here", "secret", "secret-key"}

_ephemeral_secret: str | None = None


def _flag(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def is_production() -> bool:
    """``APP_ENV=production`` turns on the strict checks (mandatory ``SECRET_KEY``...)."""
    return os.getenv("APP_ENV", "development").strip().lower() == "production"


def cookie_secure() -> bool:
    """Whether cookies get the ``Secure`` attribute (set ``COOKIE_SECURE=1`` behind HTTPS)."""
    return _flag("COOKIE_SECURE", False)


def trust_proxy_headers() -> bool:
    """Whether ``X-Forwarded-For`` identifies the client (only behind a proxy you control)."""
    return _flag("TRUST_PROXY_HEADERS", False)


def allow_registration() -> bool:
    """Open sign-up: on by default in development, off by default in production."""
    return _flag("ALLOW_REGISTRATION", not is_production())


def session_ttl_hours() -> int:
    """Session lifetime in hours (``SESSION_TTL_HOURS``, default 168 = 7 days)."""
    try:
        hours = int(os.getenv("SESSION_TTL_HOURS", DEFAULT_SESSION_TTL_HOURS))
    except ValueError:
        return DEFAULT_SESSION_TTL_HOURS
    return hours if hours > 0 else DEFAULT_SESSION_TTL_HOURS


def validate_startup() -> None:
    """Fail fast on an unsafe production configuration.

    Raises:
        RuntimeError: ``APP_ENV=production`` without a strong ``SECRET_KEY``.
    """
    if not is_production():
        return
    key = os.getenv("SECRET_KEY", "").strip()
    if not key:
        raise RuntimeError("SECRET_KEY is required when APP_ENV=production.")
    if key.lower() in PLACEHOLDER_SECRETS or len(key) < MIN_PRODUCTION_SECRET_LENGTH:
        raise RuntimeError(
            f"SECRET_KEY must be a random value of at least {MIN_PRODUCTION_SECRET_LENGTH} characters "
            "(generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\")."
        )
    if not cookie_secure():
        logger.warning("APP_ENV=production but COOKIE_SECURE is not 1: session cookies will travel over plain HTTP.")


def secret_key() -> bytes:
    """Key used to sign session cookies and derive CSRF tokens.

    In development a missing ``SECRET_KEY`` falls back to a random per-process key (with a
    warning): sessions then end whenever the server restarts.
    """
    global _ephemeral_secret
    configured = os.getenv("SECRET_KEY", "").strip()
    if configured:
        return configured.encode("utf-8")
    if _ephemeral_secret is None:
        _ephemeral_secret = secrets.token_urlsafe(48)
        logger.warning("SECRET_KEY is not set: using a temporary key, sessions will not survive a restart.")
    return _ephemeral_secret.encode("utf-8")
