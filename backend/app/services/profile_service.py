"""Candidate profile (personal details shown in the Resume Viewer and stamped on drafts).

The real profile lives in ``storage/profile.json``, which is git-ignored because it holds
personal data. A fresh clone only has ``storage/profile.example.json`` (all fields empty),
so the app falls back to it instead of failing, and logs how to create the real file.
"""

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger("uvicorn.error")

PROFILE_PATH = Path("storage/profile.json")
EXAMPLE_PROFILE_PATH = Path("storage/profile.example.json")


class ProfileError(Exception):
    """Raised when no usable profile file exists or it is not valid JSON."""


def load_profile() -> dict[str, Any]:
    """Return the candidate profile, falling back to the bundled example.

    Returns:
        The parsed JSON object from ``storage/profile.json`` or, when that file is
        missing, from ``storage/profile.example.json``.

    Raises:
        ProfileError: Neither file exists, or the file found is not a JSON object.
    """
    if PROFILE_PATH.exists():
        path = PROFILE_PATH
    elif EXAMPLE_PROFILE_PATH.exists():
        logger.warning(
            "%s not found; using %s. Copy the example to %s and fill it in.",
            PROFILE_PATH, EXAMPLE_PROFILE_PATH, PROFILE_PATH.name,
        )
        path = EXAMPLE_PROFILE_PATH
    else:
        raise ProfileError(
            f"No profile found. Create {PROFILE_PATH} (copy {EXAMPLE_PROFILE_PATH} and fill it in)."
        )

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProfileError(f"Could not read {path}: {error}") from error
    if not isinstance(data, dict):
        raise ProfileError(f"{path} must contain a JSON object.")
    return data


def get_profile() -> dict[str, Any]:
    """Return the profile for the ``GET /api/profile`` endpoint (see :func:`load_profile`)."""
    return load_profile()


def full_name() -> str:
    """Return the candidate's full name, or ``""`` if no usable profile is available."""
    try:
        info = load_profile().get("personal_information") or {}
    except ProfileError:
        return ""
    return str(info.get("full_name") or "").strip()
