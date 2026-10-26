"""``/api/dashboard`` route: KPIs and chart data computed from all applications."""

from fastapi import APIRouter, Depends

from ..deps import get_db
from ..schemas.dashboard import DashboardOverview
from ..services.dashboard_service import get_dashboard_overview

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview", response_model=DashboardOverview)
def dashboard_overview(db=Depends(get_db)):
    """Return KPIs, monthly/status trends, top opportunities and the pipeline table."""
    return get_dashboard_overview(db)
