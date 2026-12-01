import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { Briefcase, ChevronDown, FileText, Gauge, IdCard, Loader2, Sparkles, StickyNote } from 'lucide-react'

import { useAnalyzeApplication, useCreateApplication } from '../../api/applications'
import { APPLICATION_STATUSES, normalizeApplicationData } from '../../types/application'
import type { ParsedApplicationData } from '../../types/application'
import type { ResumeJson } from '../../types/ats'
import { usePersistentState } from '../../utils/usePersistentState'
import DropZone from './DropZone'

// `File` objects cannot be serialised, so the dropped CV is held in module memory instead:
// it survives navigation between sections and is gone when the app is closed or reloaded.
let heldCvFile: File | null = null

interface AtsHandoffState {
  resumeJson: ResumeJson
  jobDescription: string
  cvFile: File
}

const EMPTY_FORM: ParsedApplicationData = {
  company: '',
  job_title: '',
  job_description: '',
  skills_have: '',
  skills_missing: '',
  status: 'In Progress',
  job_url: '',
  interest_level: 5,
  notes: '',
  ats_score: null,
  keyword_match: 0,
}

function Collapsible({
  icon,
  title,
  defaultOpen = true,
  children,
}: {
  icon: React.ElementType
  title: string
  defaultOpen?: boolean
  children: React.ReactNode
}) {
  const Icon = icon
  return (
    <details open={defaultOpen} className="group border-b border-border py-4 first:pt-0 last:border-b-0">
      <summary className="flex cursor-pointer list-none items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary marker:content-none">
        <Icon size={14} strokeWidth={2.5} />
        {title}
        <ChevronDown size={14} className="ml-auto text-text-secondary transition-transform group-open:rotate-180" />
      </summary>
      <div className="pt-3">{children}</div>
    </details>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="font-semibold text-text-primary">{label}</span>
      {children}
    </label>
  )
}

const inputClass =
  'w-full rounded-lg border border-transparent bg-bg-main px-3 py-2 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card'
const textareaClass = `${inputClass} resize-none`

export default function AddApplicationPage() {
  const location = useLocation()
  const [form, setForm] = usePersistentState<ParsedApplicationData>('addApplication.form', EMPTY_FORM)
  const [cvFile, setCvFileState] = useState<File | null>(heldCvFile)
  const [jsonFileName, setJsonFileName] = usePersistentState<string | null>('addApplication.jsonFileName', null)
  const [jsonError, setJsonError] = useState<string | null>(null)
  const [successMessage, setSuccessMessage] = useState<string | null>(null)

  const [postingText, setPostingText] = usePersistentState('addApplication.postingText', '')
  const [postingUrl, setPostingUrl] = usePersistentState('addApplication.postingUrl', '')
  const [aiMessage, setAiMessage] = usePersistentState<string | null>('addApplication.aiMessage', null)

  function setCvFile(file: File | null) {
    heldCvFile = file
    setCvFileState(file)
  }

  function handleClear() {
    setForm(EMPTY_FORM)
    setCvFile(null)
    setJsonFileName(null)
    setJsonError(null)
    setPostingText('')
    setPostingUrl('')
    setAiMessage(null)
    setSuccessMessage(null)
  }

  const createMutation = useCreateApplication()
  const analyzeMutation = useAnalyzeApplication()

  useEffect(() => {
    const handoff = location.state as AtsHandoffState | null
    if (!handoff) return

    const resume = handoff.resumeJson
    setForm(
      normalizeApplicationData({
        company: resume.company ?? '',
        job_title: resume.job_title ?? '',
        job_description: handoff.jobDescription,
        skills_have: resume.skills ?? [],
        skills_missing: '',
        status: 'In Progress',
        job_url: '',
        interest_level: 5,
        notes: 'Generated via AI ATS module.',
        ats_score: resume.ats_score ?? null,
        keyword_match: (resume.keywords ?? []).length,
      }),
    )
    setCvFile(handoff.cvFile)
    window.history.replaceState({}, '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function set<K extends keyof ParsedApplicationData>(key: K, value: ParsedApplicationData[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  function handleJsonFile(file: File) {
    setJsonError(null)
    const reader = new FileReader()
    reader.onload = () => {
      try {
        const data = JSON.parse(String(reader.result))
        setForm(normalizeApplicationData(data))
        setJsonFileName(file.name)
      } catch {
        setJsonError('Could not parse this file as JSON.')
      }
    }
    reader.readAsText(file)
  }

  function handleCvFile(file: File) {
    setCvFile(file)
  }

  function handleAutofill() {
    setAiMessage(null)
    setSuccessMessage(null)
    const formData = new FormData()
    formData.append('job_description', postingText)
    formData.append('job_url', postingUrl)
    if (cvFile) formData.append('file', cvFile)

    analyzeMutation.mutate(formData, {
      onSuccess: ({ cv_source, ...draft }) => {
        setForm(draft)
        setAiMessage(
          cv_source === 'uploaded_cv'
            ? `Filled using ${cvFile?.name ?? 'your CV'}. Review the fields below, then save.`
            : 'No CV dropped, so your Resume Generator Knowledge Base was used. Review the fields below, then save.',
        )
      },
    })
  }

  function analyzeErrorMessage() {
    // ApiError already carries FastAPI's `detail` text.
    return (analyzeMutation.error as Error).message
  }

  function handleSave() {
    setSuccessMessage(null)
    const formData = new FormData()
    formData.append('company', form.company)
    formData.append('job', form.job_title)
    formData.append('status', form.status || 'In Progress')
    formData.append('job_description', form.job_description)
    formData.append('skills_have', form.skills_have)
    formData.append('skills_missing', form.skills_missing)
    formData.append('job_url', form.job_url)
    formData.append('interest_level', String(form.interest_level))
    formData.append('keyword_match', String(form.keyword_match))
    if (form.ats_score !== null) formData.append('ats_score', String(form.ats_score))
    formData.append('notes', form.notes)
    if (cvFile) formData.append('file', cvFile)

    createMutation.mutate(formData, {
      onSuccess: (created) => {
        handleClear()
        setSuccessMessage(`Saved application for ${created.company || 'this role'}.`)
      },
    })
  }

  const canSave = form.company.trim().length > 0 && form.job_title.trim().length > 0

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-extrabold">Add Application</h1>
        <p className="text-sm text-text-secondary">
          Drop your CV, paste the job description and let the AI fill the form — or drop an application JSON. Review
          before saving.
        </p>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <DropZone
          title="CV File"
          hint="PDF, DOCX, TXT or JSON resume file."
          accept=".pdf,.docx,.txt,.json"
          filename={cvFile?.name ?? null}
          onFile={handleCvFile}
          onClear={() => setCvFile(null)}
        />
        <DropZone
          title="Application JSON"
          hint="Drop a JSON file to auto-fill the form below."
          accept=".json"
          filename={jsonFileName}
          onFile={handleJsonFile}
          onClear={() => setJsonFileName(null)}
        />
      </div>
      {jsonError ? <div className="text-sm text-error">{jsonError}</div> : null}

      <div className="rounded-2xl border border-btn-primary/30 bg-card p-5 shadow-sm">
        <div className="mb-1 flex items-center gap-2 text-base font-bold">
          <Sparkles size={17} className="text-btn-primary" />
          AI assistant
        </div>
        <p className="mb-3 text-xs text-text-secondary">
          Paste the job posting and click Auto-fill. The AI compares it with the CV dropped above (or your Knowledge Base)
          and fills company, title, skills, ATS score, notes and the rest of the form.
        </p>
        <textarea
          className={`${textareaClass} min-h-[140px] resize-y`}
          rows={6}
          placeholder="Paste the full job description here (any language, messy text is fine)…"
          value={postingText}
          onChange={(e) => setPostingText(e.target.value)}
          disabled={analyzeMutation.isPending}
        />
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <input
            className={`${inputClass} min-w-[220px] flex-1`}
            placeholder="Job URL (optional)"
            value={postingUrl}
            onChange={(e) => setPostingUrl(e.target.value)}
            disabled={analyzeMutation.isPending}
          />
          <span className="text-xs text-text-secondary">
            CV: {cvFile ? <strong className="text-text-primary">{cvFile.name}</strong> : 'Knowledge Base (no file dropped)'}
          </span>
          <button
            type="button"
            onClick={handleAutofill}
            disabled={!postingText.trim() || analyzeMutation.isPending}
            className="flex items-center gap-2 rounded-full bg-btn-primary px-5 py-2 text-sm font-bold text-white shadow-sm hover:bg-btn-hover disabled:opacity-50"
          >
            {analyzeMutation.isPending ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
            {analyzeMutation.isPending ? 'Analyzing…' : 'Auto-fill with AI'}
          </button>
        </div>
        {analyzeMutation.isPending ? (
          <div className="mt-3 text-xs text-text-secondary">Reading the posting and your CV — this can take up to a minute…</div>
        ) : null}
        {analyzeMutation.isError ? <div className="mt-3 text-sm text-error">{analyzeErrorMessage()}</div> : null}
        {aiMessage && !analyzeMutation.isPending ? (
          <div className="mt-3 text-sm font-semibold text-success">{aiMessage}</div>
        ) : null}
      </div>

      <div className="rounded-2xl border border-border bg-card px-6 py-1 shadow-sm">
        <div className="border-b border-border py-4">
          <div className="mb-3 flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
            <IdCard size={14} strokeWidth={2.5} />
            Details
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Company">
              <input className={inputClass} value={form.company} onChange={(e) => set('company', e.target.value)} />
            </Field>
            <Field label="Job Title">
              <input className={inputClass} value={form.job_title} onChange={(e) => set('job_title', e.target.value)} />
            </Field>
            <Field label="Status">
              <select className={inputClass} value={form.status} onChange={(e) => set('status', e.target.value)}>
                {APPLICATION_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Job URL">
              <input className={inputClass} value={form.job_url} onChange={(e) => set('job_url', e.target.value)} />
            </Field>
          </div>
        </div>

        <Collapsible icon={FileText} title="Job Description" defaultOpen={Boolean(form.job_description)}>
          <textarea
            className={textareaClass}
            rows={4}
            value={form.job_description}
            onChange={(e) => set('job_description', e.target.value)}
          />
        </Collapsible>

        <Collapsible icon={Briefcase} title="Skills" defaultOpen={Boolean(form.skills_have || form.skills_missing)}>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Skills I Have">
              <textarea
                className={textareaClass}
                rows={3}
                value={form.skills_have}
                onChange={(e) => set('skills_have', e.target.value)}
              />
            </Field>
            <Field label="Skills To Learn">
              <textarea
                className={textareaClass}
                rows={3}
                value={form.skills_missing}
                onChange={(e) => set('skills_missing', e.target.value)}
              />
            </Field>
          </div>
        </Collapsible>

        <div className="border-b border-border py-4 last:border-b-0">
          <div className="mb-3 flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
            <Gauge size={14} strokeWidth={2.5} />
            ATS Metrics
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Field label="ATS Score">
              <input
                type="number"
                min={0}
                max={100}
                className={inputClass}
                value={form.ats_score ?? ''}
                onChange={(e) => set('ats_score', e.target.value === '' ? null : Number(e.target.value))}
              />
            </Field>
            <Field label="Keyword Match">
              <input
                type="number"
                min={0}
                max={100}
                className={inputClass}
                value={form.keyword_match}
                onChange={(e) => set('keyword_match', Number(e.target.value))}
              />
            </Field>
            <Field label="Interest Level">
              <input
                type="number"
                min={1}
                max={10}
                className={inputClass}
                value={form.interest_level}
                onChange={(e) => set('interest_level', Number(e.target.value))}
              />
            </Field>
          </div>
        </div>

        <Collapsible icon={StickyNote} title="Notes" defaultOpen={Boolean(form.notes)}>
          <textarea className={textareaClass} rows={3} value={form.notes} onChange={(e) => set('notes', e.target.value)} />
        </Collapsible>
      </div>

      <div className="flex items-center justify-end gap-3">
        {successMessage ? <span className="text-sm font-semibold text-success">{successMessage}</span> : null}
        <button
          type="button"
          onClick={handleClear}
          className="rounded-full px-5 py-2.5 text-sm font-bold text-text-secondary hover:bg-bg-main hover:text-text-primary"
        >
          Clear
        </button>
        {createMutation.isError ? (
          <span className="text-sm text-error">{(createMutation.error as Error).message}</span>
        ) : null}
        <button
          type="button"
          disabled={!canSave || createMutation.isPending}
          onClick={handleSave}
          className="rounded-full bg-success px-6 py-2.5 text-sm font-bold text-white shadow-sm hover:opacity-90 disabled:opacity-50"
        >
          {createMutation.isPending ? 'Saving…' : 'Save Application'}
        </button>
      </div>
    </div>
  )
}
