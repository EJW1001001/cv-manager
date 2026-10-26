/**
 * React Query hooks for the Gmail inbox agent (`/api/inbox`).
 *
 * A sync runs as a background job (poll with {@link useSyncJob}); it stores suggestions
 * that the user then accepts or dismisses. Accepting changes applications, so it also
 * invalidates the application list and dashboard.
 *
 * @packageDocumentation
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { AcceptSuggestionPayload, EmailSuggestion, InboxStatus, SyncJobStatus } from '../types/inbox'

/** `pending` = awaiting review; `history` = accepted or dismissed. */
export type SuggestionView = 'pending' | 'history'

/** Query hook: is Gmail configured, which address, and the lookback window in days. */
export function useInboxStatus() {
  return useQuery({ queryKey: ['inbox-status'], queryFn: () => apiFetch<InboxStatus>('/inbox/status') })
}

/** Query hook for email suggestions in the given view, newest first. */
export function useSuggestions(view: SuggestionView) {
  return useQuery({
    queryKey: ['inbox-suggestions', view],
    queryFn: () => apiFetch<EmailSuggestion[]>(`/inbox/suggestions?view=${view}`),
  })
}

/** Mutation that starts an inbox sync job (400 if Gmail is not configured). */
export function useStartSync() {
  return useMutation({
    mutationFn: () => apiFetch<{ job_id: string }>('/inbox/sync', { method: 'POST' }),
  })
}

/** Mutation that stops a running sync job. */
export function useCancelSync() {
  return useMutation({
    mutationFn: (jobId: string) => apiFetch<void>(`/inbox/jobs/${jobId}/cancel`, { method: 'POST' }),
  })
}

/**
 * Poll a sync job every 2 s until it finishes.
 * @param jobId - Job to watch, or `null` to disable the query.
 */
export function useSyncJob(jobId: string | null) {
  return useQuery({
    queryKey: ['inbox-sync', jobId],
    queryFn: () => apiFetch<SyncJobStatus>(`/inbox/jobs/${jobId}`),
    enabled: jobId !== null,
    refetchInterval: (query) => (!query.state.data || query.state.data.status === 'running' ? 2000 : false),
  })
}

/** Refresh every view that a suggestion decision can change. */
function useInvalidateAfterChange() {
  const queryClient = useQueryClient()
  return () => {
    queryClient.invalidateQueries({ queryKey: ['inbox-suggestions'] })
    queryClient.invalidateQueries({ queryKey: ['applications'] })
    queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] })
  }
}

/**
 * Mutation that applies a suggestion. The payload can override the matched
 * application, the status, or force creating a new application.
 */
export function useAcceptSuggestion() {
  const invalidate = useInvalidateAfterChange()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: AcceptSuggestionPayload }) =>
      apiFetch<{ application_id: number }>(`/inbox/suggestions/${id}/accept`, {
        method: 'POST',
        body: JSON.stringify(payload),
      }),
    onSuccess: invalidate,
  })
}

/** Mutation that dismisses a suggestion without touching any application. */
export function useDismissSuggestion() {
  const invalidate = useInvalidateAfterChange()
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/inbox/suggestions/${id}/dismiss`, { method: 'POST' }),
    onSuccess: invalidate,
  })
}
