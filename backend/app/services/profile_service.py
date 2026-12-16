"""Candidate profile (personal details shown in the Resume Viewer and stamped on drafts).

Each user has their own profile. It lives in the database (table ``profile``, one row per
``user_id``) as an ordered list of sections, each
with ordered fields::

    [{"id": "personal_information", "title": "Personal Information",
      "fields": [{"id": "full_name", "label": "full name", "value": "Jane Doe"}]}]

``id`` never changes, so the app keeps finding ``full_name``, ``email``, ... after the
user renames a title; ``label`` is the editable title.

The first time it is read, the table is filled from ``storage/users/<id>/profile.json``
(git-ignored, personal data; the pre-login ``storage/profile.json`` is moved there when the
first account is created). From then on that file is ignored. Without it, the shared empty
``storage/profile.example.json`` is shown and nothing is stored until the user edits.
"""

import json
from pathlib import Path
from typing import Any

from Database.queries import GET_PROFILE, UPSERT_PROFILE

from . import user_storage

EXAMPLE_PROFILE_PATH = Path("storage/profile.example.json")

SECTION_ORDER = (
    "personal_information",
    "education",
    "languages",
    "employment",
    "salary",
    "profiles",
    "preferences",
)


class ProfileError(Exception):
    """Raised when there is no stored profile and no usable profile file."""


def _read_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProfileError(f"Could not read {path}: {error}") from error
    if not isinstance(data, dict):
        raise ProfileError(f"{path} must contain a JSON object.")
    return data


def _field(field_id: str, value: Any, label: str | None = None) -> dict[str, Any]:
    return {"id": field_id, "label": field_id.replace("_", " ") if label is None else label, "value": value}


def _sections_from_file(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert the ``profile.json`` shape into ordered sections."""
    keys = [key for key in SECTION_ORDER if key in data]
    keys += [key for key in data if key not in SECTION_ORDER]
    sections = []
    loose = []
    for key in keys:
        value = data[key]
        if key == "languages" and isinstance(value, list):
            entries = [item for item in value if isinstance(item, dict) and item.get("language")]
            fields = [
                _field(f"language_{index}", item.get("level", ""), str(item["language"]))
                for index, item in enumerate(entries, start=1)
            ]
        elif isinstance(value, dict):
            fields = [_field(field_id, item) for field_id, item in value.items()]
        else:
            loose.append(_field(key, value))
            continue
        sections.append({"id": key, "title": key.replace("_", " ").title(), "fields": fields})
    if loose:
        sections.append({"id": "other", "title": "Other", "fields": loose})
    return sections


def get_sections(db, user_id: int) -> list[dict[str, Any]]:
    """Return the stored profile, importing ``profile.json`` on first use.

    Raises:
        ProfileError: Nothing is stored and no usable profile file exists.
    """
    row = db.fetch_one(GET_PROFILE, (user_id,))
    if row:
        return json.loads(row["data"])
    profile_path = user_storage.profile_path(user_id)
    if profile_path.exists():
        return save_sections(db, user_id, _sections_from_file(_read_file(profile_path)))
    if EXAMPLE_PROFILE_PATH.exists():
        return _sections_from_file(_read_file(EXAMPLE_PROFILE_PATH))
    raise ProfileError(
        f"No profile found. Create {profile_path} (copy {EXAMPLE_PROFILE_PATH} and fill it in)."
    )


def save_sections(db, user_id: int, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace the user's stored profile, keeping the given order of sections and fields."""
    db.execute(UPSERT_PROFILE, (user_id, json.dumps(sections, ensure_ascii=False)))
    return sections


def load_profile(db, user_id: int) -> dict[str, Any]:
    """Return the profile as ``{section_id: {field_id: value}}``.

    ``languages`` keeps its list shape: ``[{"language": label, "level": value}]``.

    Raises:
        ProfileError: See :func:`get_sections`.
    """
    profile: dict[str, Any] = {}
    for section in get_sections(db, user_id):
        if section["id"] == "languages":
            profile["languages"] = [
                {"language": field["label"], "level": field["value"]} for field in section["fields"]
            ]
        else:
            profile[section["id"]] = {field["id"]: field["value"] for field in section["fields"]}
    return profile


def full_name(db, user_id: int) -> str:
    """Return the candidate's full name, or ``""`` if no usable profile is available."""
    try:
        info = load_profile(db, user_id).get("personal_information") or {}
    except ProfileError:
        return ""
    return str(info.get("full_name") or "").strip()
