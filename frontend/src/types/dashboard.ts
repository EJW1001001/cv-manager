export interface Kpis {
  total_applications: number
  avg_ats_score: number
  avg_keyword_match: number
  avg_response_days: number
}

export interface MonthCount {
  month: string
  count: number
}

export interface StatusCount {
  status: string
  count: number
}

export interface Trends {
  applications_per_month: MonthCount[]
  status_breakdown: StatusCount[]
}

export interface Opportunity {
  company: string
  ats_score: number
  keyword_match: number
}

export interface TopOpportunities {
  by_ats: Opportunity[]
  by_keyword_match: Opportunity[]
}

export interface PipelineRow {
  id: number
  company: string
  ats_score: number
  keyword_match: number
  interest_level: number
}

export interface DashboardOverview {
  kpis: Kpis
  trends: Trends
  top_opportunities: TopOpportunities
  pipeline: PipelineRow[]
}
