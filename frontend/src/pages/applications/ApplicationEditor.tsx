import { useEffect, useRef, useState } from 'react'
import {
  Briefcase,
  Building2,
  CalendarClock,
  ChevronDown,
  FileText,
  Gauge,
  Link2,
  Paperclip,
  StickyNote,
  Trash2,
} from 'lucide-react'

import type { Application, ApplicationUpdatePayload } from '../../types/application'
import { APPLICATION_STATUSES } from '../../types/application'
import { resumeDownloadUrl, useDeleteApplication, useUpdateApplication, useUploadResume } from '../../api/applications'
import { scoreColor } from '../../theme/tokens'

function toPayload(app: Application): ApplicationUpdatePayload {
  return {
    company: app.company,
    job: app.job,
    status: app.status,
    date_sent: app.date_sent,
    date_closed: app.date_closed,
    resume_id: app.resume_id,
    job_description: app.job_description,
    skills_have: app.skills_have,
    skills_missing: app.skills_missing,
    ats_score: app.ats_score,
    keyword_match: app.keyword_match,
    interest_level: app.interest_level,
    interview: app.interview,
    interview_date: app.interview_date,
    interview_description: app.interview_description,
    notes: app.notes,
    job_url: app.job_url,
  }
}

function SectionHeader({ icon: Icon, children }: { icon: React.ElementType; children: React.ReactNode }) {
  return (
    <div className="mb-3 flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
      <Icon size={14} strokeWidth={2.5} />
      {children}
    </div>
  )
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

interface ApplicationEditorProps {
  application: Application
  onDeleted: () => void
}

export default function ApplicationEditor({ application, onDeleted }: ApplicationEditorProps) {
  const [form, setForm] = useState<ApplicationUpdatePayload>(() => toPayload(application))
  const fileInputRef = useRef<HTMLInputElement>(null)

  const updateMutation = useUpdateApplication()
  const deleteMutation = useDeleteApplication()
  const uploadMutation = useUploadResume()

  useEffect(() => {
    setForm(toPayload(application))
  }, [application])

  function set<K extends keyof ApplicationUpdatePayload>(key: K, value: ApplicationUpdatePayload[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  function handleSave() {
    updateMutation.mutate({ id: application.id, payload: form })
  }

  function handleDelete() {
    if (!window.confirm(`Delete the application for ${application.company}?`)) return
    deleteMutation.mutate(application.id, { onSuccess: onDeleted })
  }

  function handleFileChange(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    uploadMutation.mutate({ id: application.id, file })
    event.target.value = ''
  }

  return (
    <div className="flex h-full flex-col rounded-2xl border border-border bg-card shadow-sm">
      <div className="flex items-center justify-between gap-4 border-b border-border px-6 py-4">
        <div className="min-w-0">
          <div className="truncate text-lg font-extrabold">{application.company || 'Untitled'}</div>
          <div className="truncate text-sm text-text-secondary">{application.job || 'No title'}</div>
        </div>
        <div
          className="flex shrink-0 items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-bold text-white shadow-sm"
          style={{ backgroundColor: scoreColor(application.ats_score ?? 0) }}
        >
          <Gauge size={14} strokeWidth={2.5} />
          {application.ats_score ?? '—'}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-1">
        <div className="border-b border-border py-4">
          <SectionHeader icon={Building2}>Details</SectionHeader>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Company">
              <input className={inputClass} value={form.company} onChange={(e) => set('company', e.target.value)} />
            </Field>
            <Field label="Job Title">
              <input className={inputClass} value={form.job} onChange={(e) => set('job', e.target.value)} />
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
              <div className="relative">
                <Link2 size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-secondary" />
                <input
                  className={`${inputClass} pl-8`}
                  value={form.job_url}
                  onChange={(e) => set('job_url', e.target.value)}
                />
              </div>
            </Field>
            <Field label="Date Sent">
              <input
                type="date"
                className={inputClass}
                value={form.date_sent ?? ''}
                onChange={(e) => set('date_sent', e.target.value || null)}
              />
            </Field>
            <Field label="Date Closed">
              <input
                type="date"
                className={inputClass}
                value={form.date_closed ?? ''}
                onChange={(e) => set('date_closed', e.target.value || null)}
              />
            </Field>
          </div>

          <div className="mt-3 flex items-center gap-3 rounded-xl bg-bg-main px-3.5 py-2.5">
            <Paperclip size={16} className="shrink-0 text-text-secondary" />
            <div className="min-w-0 flex-1 truncate text-sm">{application.resume_filename ?? 'No CV linked'}</div>
            {application.resume_filepath ? (
              <a
                href={resumeDownloadUrl(application.id)}
                target="_blank"
                rel="noreferrer"
                className="shrink-0 rounded-lg bg-card px-3 py-1.5 text-xs font-bold text-text-primary shadow-sm hover:bg-hover hover:text-btn-primary"
              >
                View
              </a>
            ) : null}
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="shrink-0 rounded-lg bg-card px-3 py-1.5 text-xs font-bold text-text-primary shadow-sm hover:bg-hover hover:text-btn-primary"
            >
              {uploadMutation.isPending ? 'Uploading…' : 'Change'}
            </button>
            <input ref={fileInputRef} type="file" accept=".pdf,.docx" className="hidden" onChange={handleFileChange} />
          </div>
        </div>

        <Collapsible icon={FileText} title="Job Description">
          <textarea
            className={textareaClass}
            rows={4}
            value={form.job_description}
            onChange={(e) => set('job_description', e.target.value)}
          />
        </Collapsible>

        <Collapsible icon={Briefcase} title="Skills">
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

        <div className="border-b border-border py-4">
          <SectionHeader icon={Gauge}>ATS Metrics</SectionHeader>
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

        <div className="border-b border-border py-4">
          <div className="mb-3 flex items-center justify-between">
            <div className="flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
              <CalendarClock size={14} strokeWidth={2.5} />
              Interview
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={form.interview}
              onClick={() => set('interview', !form.interview)}
              className={`relative h-6 w-11 shrink-0 rounded-full transition-colors ${
                form.interview ? 'bg-btn-primary' : 'bg-border'
              }`}
            >
              <span
                className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${
                  form.interview ? 'translate-x-5' : 'translate-x-0.5'
                }`}
              />
            </button>
          </div>
          {form.interview ? (
            <div className="flex flex-col gap-3">
              <Field label="Interview Date">
                <input
                  type="date"
                  className={inputClass}
                  value={form.interview_date ?? ''}
                  onChange={(e) => set('interview_date', e.target.value || null)}
                />
              </Field>
              <Field label="Interview Notes">
                <textarea
                  className={textareaClass}
                  rows={3}
                  value={form.interview_description}
                  onChange={(e) => set('interview_description', e.target.value)}
                />
              </Field>
            </div>
          ) : (
            <div className="text-sm text-text-secondary">No interview scheduled yet.</div>
          )}
        </div>

        <Collapsible icon={StickyNote} title="Notes" defaultOpen={Boolean(application.notes)}>
          <textarea
            className={textareaClass}
            rows={3}
            value={form.notes}
            onChange={(e) => set('notes', e.target.value)}
          />
        </Collapsible>
      </div>

      <div className="flex items-center justify-end gap-3 border-t border-border px-6 py-4">
        {updateMutation.isError ? (
          <span className="text-sm text-error">{(updateMutation.error as Error).message}</span>
        ) : null}
        <button
          type="button"
          onClick={handleDelete}
          className="flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-bold text-error hover:bg-error/10"
        >
          <Trash2 size={15} />
          Delete
        </button>
        <button
          type="button"
          onClick={handleSave}
          disabled={updateMutation.isPending}
          className="rounded-full bg-btn-primary px-5 py-2 text-sm font-bold text-white shadow-sm hover:bg-btn-hover disabled:opacity-60"
        >
          {updateMutation.isPending ? 'Saving…' : 'Save Changes'}
        </button>
      </div>
    </div>
  )
}
