"""Where each user's personal files live: ``storage/users/<user_id>/``.

Paths are relative to the working directory (the backend runs from the repo root), like
every other ``storage/`` path in the app. Shared, non-personal templates
(``storage/*.example.*``) stay directly under ``storage/``.
"""

from pathlib import Path

STORAGE_ROOT = Path("storage")


def user_dir(user_id: int) -> Path:
    """Root folder of one user. ``int()`` guards against path tricks in the id."""
    return STORAGE_ROOT / "users" / str(int(user_id))


def resumes_dir(user_id: int) -> Path:
    """Uploaded and generated CV files."""
    return user_dir(user_id) / "resumes"


def profile_path(user_id: int) -> Path:
    """Optional ``profile.json`` imported the first time the profile is read."""
    return user_dir(user_id) / "profile.json"


def base_document_path(user_id: int) -> str:
    return str(user_dir(user_id) / "base_document.tex")


def characteristics_document_path(user_id: int) -> str:
    return str(user_dir(user_id) / "characteristics_document.md")


def prompts_path(user_id: int) -> str:
    return str(user_dir(user_id) / "prompts.json")


def base_document_preview_path(user_id: int) -> str:
    return str(resumes_dir(user_id) / "_base_document_preview.pdf")


def is_within_user_dir(path: str | Path, user_id: int) -> bool:
    """``True`` when ``path`` resolves inside the user's folder (blocks reading/deleting elsewhere)."""
    try:
        return Path(path).resolve().is_relative_to(user_dir(user_id).resolve())
    except (OSError, ValueError):
        return False
