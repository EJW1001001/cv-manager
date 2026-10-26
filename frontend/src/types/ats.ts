export interface ResumeJson {
  personal_information?: {
    full_name?: string
    email?: string
    phone?: string
    location?: string
    linkedin_url?: string
    github_url?: string
  }
  summary?: string
  skills?: string[]
  experience?: { company?: string; role?: string; dates?: string; bullets?: string[] }[]
  projects?: { name?: string; description?: string; bullets?: string[] }[]
  education?: { institution?: string; degree?: string; dates?: string }[]
  certifications?: string[]
  languages?: string[]
  keywords?: string[]
  ats_score?: number
  generated_at?: string
  job_title?: string
  company?: string
}

export interface DraftMessage {
  id: number
  draft_id: number
  role: string
  content: string
  created_at: string
}

export interface Draft {
  id: number
  job_description: string
  admissibility_percent: number
  resume_json: ResumeJson
  resume_latex: string
  pdf_path: string
  docx_path: string
  ats_score: number | null
  messages: DraftMessage[]
}

export interface JobStatus {
  status: 'running' | 'succeeded' | 'failed' | 'cancelled'
  draft_id: number | null
  error: string | null
  started_at: number | null
  time_limit_seconds: number | null
}

export interface Documents {
  base_document: string
  characteristics_document: string
}

export interface SystemPrompt {
  key: string
  label: string
  description: string
  placeholders: string[]
  content: string
  default: string
  output_format: string
  is_custom: boolean
}
