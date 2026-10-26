"""``/api/profile`` route: read-only candidate profile for the Resume Viewer page."""

from typing import Any

from fastapi import APIRouter, HTTPException

from ..services import profile_service

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
def get_profile() -> dict[str, Any]:
    """Return ``storage/profile.json`` (or the example profile when it is missing)."""
    try:
        return profile_service.get_profile()
    except profile_service.ProfileError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
