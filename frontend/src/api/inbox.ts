import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { AcceptSuggestionPayload, EmailSuggestion, InboxStatus, SyncJobStatus } from '../types/inbox'

export type SuggestionView = 'pending' | 'history'

export function useInboxStatus() {
  return useQuery({ queryKey: ['inbox-status'], queryFn: () => apiFetch<InboxStatus>('/inbox/status') })
}

export function useSuggestions(view: SuggestionView) {
  return useQuery({
    queryKey: ['inbox-suggestions', view],
    queryFn: () => apiFetch<EmailSuggestion[]>(`/inbox/suggestions?view=${view}`),
  })
}

export function useStartSync() {
  return useMutation({
    mutationFn: () => apiFetch<{ job_id: string }>('/inbox/sync', { method: 'POST' }),
  })
}

export function useCancelSync() {
  return useMutation({
    mutationFn: (jobId: string) => apiFetch<void>(`/inbox/jobs/${jobId}/cancel`, { method: 'POST' }),
  })
}

export function useSyncJob(jobId: string | null) {
  return useQuery({
    queryKey: ['inbox-sync', jobId],
    queryFn: () => apiFetch<SyncJobStatus>(`/inbox/jobs/${jobId}`),
    enabled: jobId !== null,
    refetchInterval: (query) => (!query.state.data || query.state.data.status === 'running' ? 2000 : false),
  })
}

function useInvalidateAfterChange() {
  const queryClient = useQueryClient()
  return () => {
    queryClient.invalidateQueries({ queryKey: ['inbox-suggestions'] })
    queryClient.invalidateQueries({ queryKey: ['applications'] })
    queryClient.invalidateQueries({ queryKey: ['dashboard-overview'] })
  }
}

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

export function useDismissSuggestion() {
  const invalidate = useInvalidateAfterChange()
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/inbox/suggestions/${id}/dismiss`, { method: 'POST' }),
    onSuccess: invalidate,
  })
}
