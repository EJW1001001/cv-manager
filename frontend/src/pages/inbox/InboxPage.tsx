import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  Check,
  Inbox,
  KeyRound,
  Loader2,
  Mail,
  RefreshCw,
  Square,
  X,
} from 'lucide-react'

import {
  useAcceptSuggestion,
  useCancelSync,
  useDismissSuggestion,
  useInboxStatus,
  useStartSync,
  useSuggestions,
  useSyncJob,
  type SuggestionView,
} from '../../api/inbox'
import { useApplications } from '../../api/applications'
import { colors, statusColors } from '../../theme/tokens'
import { APPLICATION_STATUSES } from '../../types/application'
import type { Application } from '../../types/application'
import type { EmailCategory, EmailSuggestion, SyncResult } from '../../types/inbox'

const CATEGORY_META: Record<EmailCategory, { label: string; color: string }> = {
  interview: { label: 'Interview', color: colors.info },
  assessment: { label: 'Assessment', color: colors.info },
  offer: { label: 'Offer', color: colors.success },
  rejection: { label: 'Rejection', color: colors.error },
  application_received: { label: 'Application received', color: colors.btnPrimary },
  recruiter_outreach: { label: 'Recruiter', color: colors.warning },
  other_update: { label: 'Update', color: colors.textSecondary },
  not_job_related: { label: 'Not job related', color: colors.textSecondary },
}

const NEW_APPLICATION = 'new'

function errorMessage(error: unknown) {
  const message = error instanceof Error ? error.message : String(error)
  try {
    const parsed = JSON.parse(message) as { detail?: unknown }
    if (typeof parsed.detail === 'string') return parsed.detail
  } catch {
    // Not JSON: show the raw message.
  }
  return message
}

function formatDate(value: string | null) {
  if (!value) return ''
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function StatusPill({ status }: { status: string }) {
  return (
    <span
      className="rounded-full px-2 py-0.5 text-[11px] font-bold text-white"
      style={{ backgroundColor: statusColors[status] ?? statusColors.Unknown }}
    >
      {status}
    </span>
  )
}

function SetupCard({ lookbackDays }: { lookbackDays: number }) {
  return (
    <div className="rounded-2xl border border-border bg-card p-6 shadow-sm">
      <div className="mb-3 flex items-center gap-2 text-base font-bold">
        <KeyRound size={18} className="text-btn-primary" />
        Connect your Gmail
      </div>
      <ol className="flex list-decimal flex-col gap-2 pl-5 text-sm text-text-primary">
        <li>
          Turn on <strong>2-Step Verification</strong> in your Google account.
        </li>
        <li>
          Create an <strong>App Password</strong> at{' '}
          <a
            href="https://myaccount.google.com/apppasswords"
            target="_blank"
            rel="noopener noreferrer"
            className="text-btn-primary underline"
          >
            myaccount.google.com/apppasswords
          </a>{' '}
          (any name, e.g. "CV Manager").
        </li>
        <li>
          Add these lines to the <code className="rounded bg-bg-main px-1 font-mono text-[13px]">.env</code> file in the
          project root:
          <pre className="mt-2 rounded-xl bg-bg-main p-3 font-mono text-[13px]">
            {`GMAIL_ADDRESS=you@gmail.com\nGMAIL_APP_PASSWORD=abcd efgh ijkl mnop\nGMAIL_LOOKBACK_DAYS=${lookbackDays}`}
          </pre>
        </li>
        <li>Restart the backend and come back to this page.</li>
      </ol>
      <p className="mt-4 text-xs text-text-secondary">
        Access is read-only: the app never sends, deletes or marks emails as read. Only emails that look job related are
        sent to DeepSeek for analysis.
      </p>
    </div>
  )
}

function SuggestionCard({
  suggestion,
  applications,
  readOnly,
}: {
  suggestion: EmailSuggestion
  applications: Application[]
  readOnly: boolean
}) {
  const acceptMutation = useAcceptSuggestion()
  const dismissMutation = useDismissSuggestion()
  const [target, setTarget] = useState<string>(
    suggestion.application_id !== null ? String(suggestion.application_id) : NEW_APPLICATION,
  )
  const [status, setStatus] = useState<string>(suggestion.suggested_status ?? '')

  const meta = CATEGORY_META[suggestion.category] ?? CATEGORY_META.other_update
  const isNew = target === NEW_APPLICATION
  const busy = acceptMutation.isPending || dismissMutation.isPending
  const targetApp = isNew ? null : applications.find((app) => String(app.id) === target)
  const error = acceptMutation.error ?? dismissMutation.error

  function accept() {
    acceptMutation.mutate({
      id: suggestion.id,
      payload: {
        application_id: isNew ? null : Number(target),
        status: status || null,
        create_new: isNew,
      },
    })
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <div className="flex flex-col gap-2 px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className="rounded-full px-2.5 py-0.5 text-[11px] font-bold text-white"
            style={{ backgroundColor: meta.color }}
          >
            {meta.label}
          </span>
          {readOnly ? (
            <span className="rounded-full bg-bg-main px-2.5 py-0.5 text-[11px] font-bold uppercase text-text-secondary">
              {suggestion.state}
            </span>
          ) : null}
          <span className="ml-auto text-xs text-text-secondary">{formatDate(suggestion.received_at)}</span>
        </div>
        <div className="text-base font-bold text-text-primary">{suggestion.subject || '(no subject)'}</div>
        <div className="flex items-center gap-1.5 text-xs text-text-secondary">
          <Mail size={12} />
          {suggestion.from_address}
        </div>
        {suggestion.summary ? <p className="text-sm text-text-primary">{suggestion.summary}</p> : null}
        {suggestion.interview_date ? (
          <div className="flex items-center gap-1.5 text-sm font-semibold text-info">
            <CalendarClock size={14} />
            {suggestion.interview_date}
          </div>
        ) : null}
        <details className="text-xs text-text-secondary">
          <summary className="cursor-pointer select-none font-semibold hover:text-btn-primary">Show email excerpt</summary>
          <p className="mt-2 whitespace-pre-wrap rounded-xl bg-bg-main p-3">{suggestion.snippet}</p>
        </details>
      </div>

      {readOnly ? (
        suggestion.application_id !== null ? (
          <div className="border-t border-border bg-bg-main px-5 py-3 text-sm">
            <Link
              to={`/applications?id=${suggestion.application_id}`}
              className="inline-flex items-center gap-1.5 font-semibold text-btn-primary hover:underline"
            >
              {suggestion.app_company ?? 'Application'} {suggestion.app_job ? `· ${suggestion.app_job}` : ''}
              <ArrowRight size={14} />
            </Link>
          </div>
        ) : null
      ) : (
        <div className="flex flex-col gap-3 border-t border-border bg-bg-main px-5 py-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-semibold text-text-secondary">Apply to</span>
            <select
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              disabled={busy}
              className="max-w-[340px] rounded-lg border border-border bg-card px-2.5 py-1.5 text-sm outline-none focus:border-btn-primary"
            >
              <option value={NEW_APPLICATION}>
                + New application{suggestion.company ? `: ${suggestion.company}` : ''}
                {suggestion.job ? ` – ${suggestion.job}` : ''}
              </option>
              {applications.map((app) => (
                <option key={app.id} value={String(app.id)}>
                  {app.company} – {app.job}
                </option>
              ))}
            </select>

            {targetApp ? (
              <>
                <StatusPill status={targetApp.status} />
                <ArrowRight size={14} className="text-text-secondary" />
              </>
            ) : null}

            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              disabled={busy}
              className="rounded-lg border border-border bg-card px-2.5 py-1.5 text-sm outline-none focus:border-btn-primary"
            >
              <option value="">{isNew ? 'In Progress (default)' : 'Keep current status'}</option>
              {APPLICATION_STATUSES.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2">
            {error ? <span className="mr-auto text-xs text-error">{errorMessage(error)}</span> : null}
            <button
              type="button"
              onClick={() => dismissMutation.mutate(suggestion.id)}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-full px-4 py-1.5 text-sm font-bold text-text-secondary hover:bg-card hover:text-text-primary disabled:opacity-50"
            >
              {dismissMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <X size={14} />}
              Dismiss
            </button>
            <button
              type="button"
              onClick={accept}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-full bg-btn-primary px-4 py-1.5 text-sm font-bold text-white shadow-sm hover:bg-btn-hover disabled:opacity-60"
            >
              {acceptMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}
              {isNew ? 'Create application' : 'Apply update'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function InboxPage() {
  const queryClient = useQueryClient()
  const statusQuery = useInboxStatus()
  const [view, setView] = useState<SuggestionView>('pending')
  const suggestionsQuery = useSuggestions(view)
  const pendingQuery = useSuggestions('pending')
  const { data: applications } = useApplications()

  const startSync = useStartSync()
  const cancelSync = useCancelSync()
  const [jobId, setJobId] = useState<string | null>(null)
  const jobQuery = useSyncJob(jobId)
  const [lastResult, setLastResult] = useState<SyncResult | null>(null)
  const [syncError, setSyncError] = useState<string | null>(null)

  useEffect(() => {
    const job = jobQuery.data
    if (!jobId || !job || job.status === 'running') return
    if (job.status === 'succeeded') {
      setLastResult(job.result)
      queryClient.invalidateQueries({ queryKey: ['inbox-suggestions'] })
    } else if (job.status === 'failed') {
      setSyncError(job.error ?? 'The Gmail check failed.')
    }
    setJobId(null)
  }, [jobQuery.data, jobId, queryClient])

  function checkGmail() {
    setSyncError(null)
    setLastResult(null)
    startSync.mutate(undefined, {
      onSuccess: (data) => setJobId(data.job_id),
      onError: (error) => setSyncError(errorMessage(error)),
    })
  }

  function stopSync() {
    if (!jobId) return
    cancelSync.mutate(jobId)
    setJobId(null)
    // Batches analyzed before Stop are already saved, so show them.
    queryClient.invalidateQueries({ queryKey: ['inbox-suggestions'] })
  }

  const syncing = jobId !== null || startSync.isPending
  const status = statusQuery.data
  const suggestions = suggestionsQuery.data ?? []
  const pendingCount = pendingQuery.data?.length ?? 0

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold">Inbox</h1>
          <p className="text-sm text-text-secondary">
            {status?.configured
              ? `An agent reads ${status.address} (last ${status.lookback_days} days) and suggests updates to your applications.`
              : 'Connect Gmail so an agent can find replies to your applications.'}
          </p>
        </div>
        {status?.configured ? (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={checkGmail}
              disabled={syncing}
              className="flex items-center gap-2 rounded-full bg-btn-primary px-5 py-2 text-sm font-bold text-white shadow-sm hover:bg-btn-hover disabled:opacity-60"
            >
              {syncing ? <Loader2 size={15} className="animate-spin" /> : <RefreshCw size={15} />}
              {syncing ? 'Checking Gmail…' : 'Check Gmail'}
            </button>
            {jobId !== null ? (
              <button
                type="button"
                onClick={stopSync}
                title="Stop the agent"
                className="flex items-center gap-1.5 rounded-full bg-error px-4 py-2 text-sm font-bold text-white shadow-sm hover:opacity-90"
              >
                <Square size={13} fill="currentColor" />
                Stop
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {statusQuery.isLoading ? <div className="text-text-secondary">Loading…</div> : null}
      {status && !status.configured ? <SetupCard lookbackDays={status.lookback_days} /> : null}

      {syncing ? (
        <div className="rounded-2xl border border-border bg-card px-5 py-3 text-sm text-text-secondary shadow-sm">
          Reading recent emails and asking the agent to analyze the job-related ones. This can take a minute…
        </div>
      ) : null}
      {syncError ? (
        <div className="flex items-start gap-2 rounded-2xl border border-error/30 bg-error/5 px-5 py-3 text-sm text-error">
          <AlertTriangle size={16} className="mt-0.5 shrink-0" />
          {syncError}
        </div>
      ) : null}
      {lastResult ? (
        <div className="rounded-2xl border border-border bg-card px-5 py-3 text-sm shadow-sm">
          Scanned <strong>{lastResult.scanned}</strong> emails · analyzed <strong>{lastResult.analyzed}</strong> new
          job-looking ones · <strong>{lastResult.new_suggestions}</strong> new suggestions
          {lastResult.ignored ? ` · ${lastResult.ignored} ignored as not job related` : ''}
        </div>
      ) : null}

      {status?.configured || suggestions.length > 0 ? (
        <>
          <div className="flex w-fit gap-1 rounded-full border border-border bg-card p-1 shadow-sm">
            {(['pending', 'history'] as const).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setView(key)}
                className={`rounded-full px-4 py-1.5 text-sm font-semibold transition-colors ${
                  view === key ? 'bg-btn-primary text-white shadow-sm' : 'text-text-secondary hover:bg-hover hover:text-btn-primary'
                }`}
              >
                {key === 'pending' ? `Pending (${pendingCount})` : 'History'}
              </button>
            ))}
          </div>

          {suggestionsQuery.isLoading ? (
            <div className="text-text-secondary">Loading suggestions…</div>
          ) : suggestions.length === 0 ? (
            <div className="flex flex-col items-center gap-2 rounded-2xl border border-border bg-card py-12 text-center text-sm text-text-secondary shadow-sm">
              <Inbox size={28} />
              {view === 'pending'
                ? 'No pending suggestions. Click "Check Gmail" to look for new replies.'
                : 'Nothing handled yet.'}
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {suggestions.map((suggestion) => (
                <SuggestionCard
                  key={suggestion.id}
                  suggestion={suggestion}
                  applications={applications ?? []}
                  readOnly={view === 'history'}
                />
              ))}
            </div>
          )}
        </>
      ) : null}
    </div>
  )
}
