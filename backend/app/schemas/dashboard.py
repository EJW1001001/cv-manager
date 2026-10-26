"""Pydantic models for ``GET /api/dashboard/overview``."""

from pydantic import BaseModel


class Kpis(BaseModel):
    total_applications: int
    avg_ats_score: float
    avg_keyword_match: float
    avg_response_days: float


class MonthCount(BaseModel):
    month: str
    count: int


class StatusCount(BaseModel):
    status: str
    count: int


class Trends(BaseModel):
    applications_per_month: list[MonthCount]
    status_breakdown: list[StatusCount]


class Opportunity(BaseModel):
    company: str
    ats_score: int
    keyword_match: int


class TopOpportunities(BaseModel):
    by_ats: list[Opportunity]
    by_keyword_match: list[Opportunity]


class PipelineRow(BaseModel):
    id: int
    company: str
    ats_score: int
    keyword_match: int
    interest_level: int


class DashboardOverview(BaseModel):
    kpis: Kpis
    trends: Trends
    top_opportunities: TopOpportunities
    pipeline: list[PipelineRow]
