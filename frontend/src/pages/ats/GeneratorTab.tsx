import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Download, Eye, FileText, FileType2, Sparkles, Trash2, UserPlus } from 'lucide-react'

import { draftDocxUrl, draftPdfUrl, useDiscardDraft, useDraft, useGenerateResume, useJobStatus, useSendChat } from '../../api/ats'
import ChatPanel from './ChatPanel'
import ScoreBadge from './ScoreBadge'

function admissibilityHint(value: number): string {
  if (value <= 0) return '0%: only technologies literally present in your Knowledge Base.'
  if (value <= 30) return `${value}%: may add a few low-learning-curve tools adjacent to your real skills.`
  if (value <= 70) return `${value}%: may add moderately related technologies commonly paired with your skills.`
  return `${value}%: may stretch aggressively to maximize ATS score while staying plausible.`
}

export default function GeneratorTab() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const [jobDescription, setJobDescription] = useState('')
  const [admissibility, setAdmissibility] = useState(30)
  const [draftId, setDraftId] = useState<number | null>(null)
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [jobKind, setJobKind] = useState<'generate' | 'chat' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const generateMutation = useGenerateResume()
  const chatMutation = useSendChat(draftId)
  const discardMutation = useDiscardDraft()
  const jobStatusQuery = useJobStatus(activeJobId)
  const draftQuery = useDraft(draftId)

  useEffect(() => {
    const status = jobStatusQuery.data
    if (!status || !activeJobId) return

    if (status.status === 'succeeded') {
      if (status.draft_id !== null) {
        queryClient.invalidateQueries({ queryKey: ['ats-draft', status.draft_id] })
        setDraftId(status.draft_id)
      }
      setActiveJobId(null)
      setJobKind(null)
    } else if (status.status === 'failed') {
      setError(status.error ?? 'Something went wrong.')
      setActiveJobId(null)
      setJobKind(null)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobStatusQuery.data, activeJobId])

  const isBusy = activeJobId !== null
  const draft = draftQuery.data ?? null

  function handleGenerate() {
    const jd = jobDescription.trim()
    if (!jd) return
    setError(null)
    const discardId = draftId
    setDraftId(null)
    generateMutation.mutate(
      { job_description: jd, admissibility_percent: admissibility, discard_draft_id: discardId },
      {
        onSuccess: (data) => {
          setActiveJobId(data.job_id)
          setJobKind('generate')
        },
        onError: (err) => setError((err as Error).message),
      },
    )
  }

  function handleSendChat(instruction: string) {
    if (!draftId) return
    setError(null)
    chatMutation.mutate(instruction, {
      onSuccess: (data) => {
        setActiveJobId(data.job_id)
        setJobKind('chat')
        queryClient.invalidateQueries({ queryKey: ['ats-draft', draftId] })
      },
      onError: (err) => setError((err as Error).message),
    })
  }

  function handleDiscard() {
    if (draftId === null) return
    if (!window.confirm('Discard the current draft and its chat history?')) return
    discardMutation.mutate(draftId, { onSuccess: () => setDraftId(null) })
  }

  async function handleAddApplication() {
    if (!draft) return
    const response = await fetch(draftPdfUrl(draft.id))
    const blob = await response.blob()
    const company = (draft.resume_json.company || 'resume').replace(/\s+/g, '_')
    const file = new File([blob], `${company}_resume.pdf`, { type: 'application/pdf' })
    navigate('/applications/new', {
      state: { resumeJson: draft.resume_json, jobDescription: draft.job_description, cvFile: file },
    })
  }

  const hasDraft = draft !== null
  const resultsReady = hasDraft && !isBusy

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_440px]">
      <div className="flex min-h-0 flex-col gap-3">
        <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
          <div className="mb-2 flex items-center gap-2 text-[13px] font-bold uppercase tracking-wide text-text-secondary">
            <FileText size={14} strokeWidth={2.5} />
            Job Description
          </div>
          <textarea
            value={jobDescription}
            onChange={(e) => setJobDescription(e.target.value)}
            placeholder="Paste the complete Job Description here..."
            className="h-28 w-full resize-none rounded-xl border border-transparent bg-bg-main px-3 py-2 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card"
          />

          <div className="mt-3 flex items-center gap-3">
            <label className="flex items-center gap-2 text-sm font-semibold text-text-secondary">
              Admissibility
              <input
                type="number"
                min={0}
                max={100}
                value={admissibility}
                onChange={(e) => setAdmissibility(Number(e.target.value))}
                className="w-16 rounded-lg border border-transparent bg-bg-main px-2 py-1.5 text-center text-sm font-bold text-text-primary outline-none focus:border-btn-primary focus:bg-card"
              />
              %
            </label>

            <button
              type="button"
              onClick={handleGenerate}
              disabled={isBusy || !jobDescription.trim()}
              className="flex flex-1 items-center justify-center gap-2 rounded-full bg-btn-primary px-4 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-btn-hover disabled:opacity-50"
            >
              <Sparkles size={15} />
              {jobKind === 'generate' ? 'Generating…' : 'Generate Resume'}
            </button>

            <button
              type="button"
              onClick={handleDiscard}
              disabled={!hasDraft || isBusy}
              className="flex items-center gap-1.5 rounded-full px-4 py-2.5 text-sm font-semibold text-text-secondary hover:bg-error/10 hover:text-error disabled:opacity-40"
            >
              <Trash2 size={14} />
              Discard
            </button>
          </div>
          <div className="mt-1.5 text-xs text-text-secondary">{admissibilityHint(admissibility)}</div>
        </div>

        {error ? <div className="rounded-xl bg-error/10 px-3 py-2 text-sm text-error">{error}</div> : null}

        <ChatPanel
          messages={draft?.messages ?? []}
          disabled={!hasDraft || isBusy}
          sending={jobKind === 'chat'}
          onSend={handleSendChat}
        />
      </div>

      <div className="flex flex-col gap-3">
        <ScoreBadge score={draft?.ats_score} />

        <div className="flex flex-1 flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
          {resultsReady ? (
            <iframe title="Resume preview" src={draftPdfUrl(draft.id)} className="min-h-[420px] w-full flex-1 xl:min-h-0" />
          ) : (
            <div className="flex min-h-[420px] flex-1 flex-col items-center justify-center gap-2 p-6 text-center text-text-secondary xl:min-h-0">
              <FileType2 size={28} className="text-btn-primary/40" />
              <div className="text-sm font-semibold">Your resume preview will appear here</div>
              <div className="text-xs">Paste a job description and click Generate Resume to get started.</div>
            </div>
          )}

          <div className="flex items-center gap-2 border-t border-border p-3">
            <button
              type="button"
              disabled={!resultsReady}
              onClick={() => draft && window.open(draftPdfUrl(draft.id), '_blank')}
              className="flex items-center gap-1.5 rounded-full bg-bg-main px-3 py-2 text-xs font-bold text-text-primary hover:bg-hover hover:text-btn-primary disabled:opacity-40"
            >
              <Eye size={13} />
              Open
            </button>
            <a
              href={draft ? draftPdfUrl(draft.id) : undefined}
              download={draft ? `${(draft.resume_json.company || 'resume').replace(/\s+/g, '_')}_resume.pdf` : undefined}
              aria-disabled={!resultsReady}
              className={`flex items-center gap-1.5 rounded-full bg-bg-main px-3 py-2 text-xs font-bold text-text-primary hover:bg-hover hover:text-btn-primary ${!resultsReady ? 'pointer-events-none opacity-40' : ''}`}
            >
              <Download size={13} />
              PDF
            </a>
            <a
              href={draft ? draftDocxUrl(draft.id) : undefined}
              download={draft ? `${(draft.resume_json.company || 'resume').replace(/\s+/g, '_')}_resume.docx` : undefined}
              aria-disabled={!resultsReady}
              className={`flex items-center gap-1.5 rounded-full bg-bg-main px-3 py-2 text-xs font-bold text-text-primary hover:bg-hover hover:text-btn-primary ${!resultsReady ? 'pointer-events-none opacity-40' : ''}`}
            >
              <Download size={13} />
              DOCX
            </a>
          </div>
        </div>

        <button
          type="button"
          disabled={!resultsReady}
          onClick={handleAddApplication}
          className="flex items-center justify-center gap-2 rounded-full bg-success px-5 py-3 text-sm font-bold text-white shadow-sm hover:opacity-90 disabled:opacity-50"
        >
          <UserPlus size={16} />
          Add Application
        </button>
      </div>
    </div>
  )
}
