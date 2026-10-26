from fastapi import APIRouter

from ..services import profile_service

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
def get_profile():
    return profile_service.get_profile()
