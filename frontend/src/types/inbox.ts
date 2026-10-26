export interface InboxStatus {
  configured: boolean
  address: string
  lookback_days: number
}

export interface SyncResult {
  scanned: number
  analyzed: number
  new_suggestions: number
  ignored: number
}

export interface SyncJobStatus {
  status: 'running' | 'succeeded' | 'failed' | 'cancelled'
  result: SyncResult | null
  error: string | null
}

export type EmailCategory =
  | 'application_received'
  | 'interview'
  | 'assessment'
  | 'rejection'
  | 'offer'
  | 'recruiter_outreach'
  | 'other_update'
  | 'not_job_related'

export interface EmailSuggestion {
  id: number
  from_address: string
  subject: string
  received_at: string | null
  snippet: string
  category: EmailCategory
  application_id: number | null
  app_company: string | null
  app_job: string | null
  app_status: string | null
  company: string
  job: string
  suggested_status: string | null
  interview_date: string | null
  summary: string
  state: 'pending' | 'accepted' | 'dismissed' | 'ignored'
}

export interface AcceptSuggestionPayload {
  application_id: number | null
  status: string | null
  create_new: boolean
}
