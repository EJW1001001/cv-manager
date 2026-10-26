import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { Download, Eye, FileText, FileType2, Sparkles, Square, Trash2, UserPlus } from 'lucide-react'

import {
  draftDocxUrl,
  draftPdfUrl,
  useCancelJob,
  useDiscardDraft,
  useDraft,
  useGenerateResume,
  useJobStatus,
  useSendChat,
} from '../../api/ats'
import { ApiError } from '../../api/client'
import { resumePdfFilename, useProfile } from '../../api/profile'
import { usePersistentState } from '../../utils/usePersistentState'
import ChatPanel from './ChatPanel'
import ScoreBadge from './ScoreBadge'


function admissibilityHint(value: number): string {
  if (value <= 0) return '0%: only technologies literally present in your Knowledge Base.'
  if (value <= 30) return `${value}%: may add a few low-learning-curve tools adjacent to your real skills.`
  if (value <= 70) return `${value}%: may add moderately related technologies commonly paired with your skills.`
  return `${value}%: may stretch aggressively to maximize ATS score while staying plausible.`
}

function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

// Seconds since the server started the job, ticking every second while it runs.
function useElapsedSeconds(startedAt: number | null | undefined): number | null {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!startedAt) return
    const interval = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(interval)
  }, [startedAt])
  return startedAt ? now / 1000 - startedAt : null
}

export default function GeneratorTab() {
  const navigate = useNavigate()
  const { data: profile } = useProfile()
  const pdfFilename = resumePdfFilename(profile)
  const queryClient = useQueryClient()

  // Persisted so the draft, its chat and any running generation survive switching sections.
  const [jobDescription, setJobDescription] = usePersistentState('ats.jobDescription', '')
  const [admissibility, setAdmissibility] = usePersistentState('ats.admissibility', 30)
  const [draftId, setDraftId] = usePersistentState<number | null>('ats.draftId', null)
  const [activeJobId, setActiveJobId] = usePersistentState<string | null>('ats.activeJobId', null)
  const [jobKind, setJobKind] = usePersistentState<'generate' | 'chat' | null>('ats.jobKind', null)
  // The draft shown before a new generation started; restored if that generation is stopped or fails.
  const [previousDraftId, setPreviousDraftId] = usePersistentState<number | null>('ats.previousDraftId', null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const generateMutation = useGenerateResume()
  const chatMutation = useSendChat(draftId)
  const discardMutation = useDiscardDraft()
  const cancelMutation = useCancelJob()
  const jobStatusQuery = useJobStatus(activeJobId)
  const draftQuery = useDraft(draftId)

  useEffect(() => {
    const status = jobStatusQuery.data
    if (!activeJobId) return

    function finish(succeededDraftId: number | null) {
      if (succeededDraftId !== null) {
        queryClient.invalidateQueries({ queryKey: ['ats-draft', succeededDraftId] })
        setDraftId(succeededDraftId)
      } else if (jobKind === 'generate' && previousDraftId !== null) {
        setDraftId(previousDraftId)
      }
      if (jobKind === 'chat' && draftId !== null) queryClient.invalidateQueries({ queryKey: ['ats-draft', draftId] })
      setPreviousDraftId(null)
      setActiveJobId(null)
      setJobKind(null)
    }

    if (jobStatusQuery.error) {
      setError(
        jobStatusQuery.error instanceof ApiError && jobStatusQuery.error.status === 404
          ? 'The previous task was interrupted (the server restarted). Your last saved draft is still here — please run it again.'
          : jobStatusQuery.error instanceof Error
            ? jobStatusQuery.error.message
            : 'The generation task is no longer available. Please generate again.',
      )
      finish(null)
      return
    }

    if (!status) return

    if (status.status === 'succeeded') {
      finish(status.draft_id)
    } else if (status.status === 'failed') {
      setError(status.error ?? 'Something went wrong.')
      finish(null)
    } else if (status.status === 'cancelled') {
      finish(null)
    }
  }, [
    jobStatusQuery.data,
    jobStatusQuery.error,
    activeJobId,
    jobKind,
    draftId,
    previousDraftId,
    queryClient,
    setActiveJobId,
    setDraftId,
    setJobKind,
    setPreviousDraftId,
  ])

  // A remembered draft may have been discarded elsewhere; forget it instead of showing an error forever.
  useEffect(() => {
    if (draftQuery.error instanceof ApiError && draftQuery.error.status === 404) setDraftId(null)
  }, [draftQuery.error, setDraftId])

  const isBusy = activeJobId !== null
  const draft = draftQuery.data ?? null
  const elapsedSeconds = useElapsedSeconds(isBusy ? jobStatusQuery.data?.started_at : null)
  const timeLimitSeconds = jobStatusQuery.data?.time_limit_seconds ?? null
  const elapsedLabel =
    elapsedSeconds === null
      ? '0:00'
      : timeLimitSeconds
        ? `${formatDuration(Math.min(elapsedSeconds, timeLimitSeconds))} / ${formatDuration(timeLimitSeconds)}`
        : formatDuration(elapsedSeconds)
  // Warn in the last minute before the backend cuts the task off.
  const nearLimit = elapsedSeconds !== null && timeLimitSeconds !== null && timeLimitSeconds - elapsedSeconds <= 60

  function handleGenerate() {
    const jd = jobDescription.trim()
    if (!jd) return
    setError(null)
    setNotice(null)
    const discardId = draftId
    setPreviousDraftId(draftId)
    setDraftId(null)
    generateMutation.mutate(
      { job_description: jd, admissibility_percent: admissibility, discard_draft_id: discardId },
      {
        onSuccess: (data) => {
          setActiveJobId(data.job_id)
          setJobKind('generate')
        },
        onError: (err) => {
          setError((err as Error).message)
          setDraftId(discardId)
          setPreviousDraftId(null)
        },
      },
    )
  }

  function handleStop() {
    if (!activeJobId) return
    // Unlock the UI right away; the backend stops at its next checkpoint and saves nothing.
    cancelMutation.mutate(activeJobId)
    if (jobKind === 'generate') {
      setDraftId(previousDraftId)
      setNotice(
        previousDraftId !== null
          ? 'Generation stopped. Your previous resume was kept.'
          : 'Generation stopped. Nothing was saved.',
      )
    } else {
      setNotice('Stopped. The resume was not changed.')
      // The backend posts a "Stopped" chat message once it reaches its checkpoint.
      window.setTimeout(() => queryClient.invalidateQueries({ queryKey: ['ats-draft', draftId] }), 1500)
    }
    setPreviousDraftId(null)
    setActiveJobId(null)
    setJobKind(null)
  }

  function handleSendChat(instruction: string) {
    if (!draftId) return
    setError(null)
    setNotice(null)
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
    const file = new File([blob], pdfFilename, { type: 'application/pdf' })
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

            {isBusy ? (
              <button
                type="button"
                onClick={handleStop}
                title="Stop the agent"
                className="flex items-center gap-1.5 rounded-full bg-error px-4 py-2.5 text-sm font-bold text-white shadow-sm hover:opacity-90"
              >
                <Square size={13} fill="currentColor" />
                Stop
                <span
                  className={`ml-1 rounded-full bg-white/20 px-2 py-0.5 font-mono text-xs tabular-nums ${nearLimit ? 'animate-pulse' : ''}`}
                  title="Elapsed time / time limit"
                >
                  {elapsedLabel}
                </span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleDiscard}
                disabled={!hasDraft}
                className="flex items-center gap-1.5 rounded-full px-4 py-2.5 text-sm font-semibold text-text-secondary hover:bg-error/10 hover:text-error disabled:opacity-40"
              >
                <Trash2 size={14} />
                Discard
              </button>
            )}
          </div>
          <div className="mt-1.5 text-xs text-text-secondary">{admissibilityHint(admissibility)}</div>
        </div>

        {error ? <div className="rounded-xl bg-error/10 px-3 py-2 text-sm text-error">{error}</div> : null}
        {notice ? (
          <div className="rounded-xl bg-bg-main px-3 py-2 text-sm font-semibold text-text-secondary">{notice}</div>
        ) : null}

        <ChatPanel
          messages={draft?.messages ?? []}
          disabled={!hasDraft || isBusy}
          sending={jobKind === 'chat'}
          onSend={handleSendChat}
          onStop={handleStop}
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
              download={draft ? pdfFilename : undefined}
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
