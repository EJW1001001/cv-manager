"""Pydantic models for ``GET /api/dashboard/overview``."""

from pydantic import BaseModel


class Kpis(BaseModel):
    """Headline averages; averages are 0 when there is no data rather than null."""

    total_applications: int
    avg_ats_score: float
    avg_keyword_match: float
    avg_response_days: float


class MonthCount(BaseModel):
    """Number of applications sent in one month (``month`` is a label such as ``Oct 2026``)."""

    month: str
    count: int


class StatusCount(BaseModel):
    """Number of applications currently in one status."""

    status: str
    count: int


class Trends(BaseModel):
    """Time series and status distribution for the dashboard charts."""

    applications_per_month: list[MonthCount]
    status_breakdown: list[StatusCount]


class Opportunity(BaseModel):
    """One application in a top-N ranking."""

    company: str
    ats_score: int
    keyword_match: int


class TopOpportunities(BaseModel):
    """Best applications ranked by ATS score and by keyword match."""

    by_ats: list[Opportunity]
    by_keyword_match: list[Opportunity]


class PipelineRow(BaseModel):
    """One row of the sortable pipeline table."""

    id: int
    company: str
    ats_score: int
    keyword_match: int
    interest_level: int


class DashboardOverview(BaseModel):
    """Everything the dashboard page needs, returned in a single request."""

    kpis: Kpis
    trends: Trends
    top_opportunities: TopOpportunities
    pipeline: list[PipelineRow]
