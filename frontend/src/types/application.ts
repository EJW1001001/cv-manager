export interface Application {
  id: number
  company: string
  job: string
  status: string
  date_sent: string | null
  date_closed: string | null
  resume_id: number | null
  job_description: string
  skills_have: string
  skills_missing: string
  ats_score: number | null
  keyword_match: number
  interest_level: number
  interview: boolean
  interview_date: string | null
  interview_description: string
  notes: string
  job_url: string
  resume_filename: string | null
  resume_filepath: string | null
  resume_file_type: string | null
}

export interface ApplicationUpdatePayload {
  company: string
  job: string
  status: string
  date_sent: string | null
  date_closed: string | null
  resume_id: number | null
  job_description: string
  skills_have: string
  skills_missing: string
  ats_score: number | null
  keyword_match: number
  interest_level: number
  interview: boolean
  interview_date: string | null
  interview_description: string
  notes: string
  job_url: string
}

export const APPLICATION_STATUSES = [
  'In Progress',
  'Interview',
  'Accepted',
  'Rejected',
  'Pending',
] as const

export interface ParsedApplicationData {
  company: string
  job_title: string
  job_description: string
  skills_have: string
  skills_missing: string
  status: string
  job_url: string
  interest_level: number
  notes: string
  ats_score: number | null
  keyword_match: number
}

export interface ApplicationDraft extends ParsedApplicationData {
  cv_source: 'uploaded_cv' | 'knowledge_base'
}

function joinSkills(value: unknown): string {
  if (Array.isArray(value)) {
    return value.map((item) => String(item).trim()).filter(Boolean).join(', ')
  }
  if (value === null || value === undefined) return ''
  return String(value)
}

function toInt(value: unknown, fallback: number): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? Math.trunc(parsed) : fallback
}

function optionalInt(value: unknown): number | null {
  if (value === null || value === undefined || value === '') return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? Math.trunc(parsed) : null
}

export function normalizeApplicationData(data: Record<string, unknown>): ParsedApplicationData {
  return {
    company: String(data.company ?? ''),
    job_title: String(data.job_title ?? data.job ?? ''),
    job_description: String(data.job_description ?? ''),
    skills_have: joinSkills(data.skills_have),
    skills_missing: joinSkills(data.skills_missing),
    status: String(data.status ?? 'In Progress'),
    job_url: String(data.job_url ?? ''),
    interest_level: toInt(data.interest_level, 5),
    notes: String(data.notes ?? ''),
    ats_score: optionalInt(data.ats_score),
    keyword_match: toInt(data.keyword_match, 0),
  }
}
