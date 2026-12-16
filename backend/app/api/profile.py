"""``/api/profile`` routes: the candidate profile edited in the Resume Viewer page."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from ..deps import current_user, get_db
from ..schemas.profile import ProfileDocument
from ..services import profile_service

router = APIRouter(prefix="/api/profile", tags=["profile"], dependencies=[Depends(current_user)])


@router.get("")
def get_profile(db=Depends(get_db), user=Depends(current_user)) -> dict[str, Any]:
    """Return the profile as ``{section_id: {field_id: value}}``."""
    try:
        return profile_service.load_profile(db, user["id"])
    except profile_service.ProfileError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@router.get("/sections", response_model=ProfileDocument)
def get_sections(db=Depends(get_db), user=Depends(current_user)):
    """Return the ordered sections and fields, with their editable titles."""
    try:
        return {"sections": profile_service.get_sections(db, user["id"])}
    except profile_service.ProfileError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@router.put("/sections", response_model=ProfileDocument)
def save_sections(payload: ProfileDocument, db=Depends(get_db), user=Depends(current_user)):
    """Persist the whole profile, including titles, values and order."""
    return {"sections": profile_service.save_sections(db, user["id"], payload.model_dump()["sections"])}
