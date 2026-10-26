import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { Documents, Draft, JobStatus, SystemPrompt } from '../types/ats'

export function useDocuments() {
  return useQuery({ queryKey: ['ats-documents'], queryFn: () => apiFetch<Documents>('/ats/documents') })
}

export function useSaveDocuments() {
  return useMutation({
    mutationFn: (payload: Documents) =>
      apiFetch<Documents>('/ats/documents', { method: 'PUT', body: JSON.stringify(payload) }),
  })
}

export function usePrompts() {
  return useQuery({ queryKey: ['ats-prompts'], queryFn: () => apiFetch<SystemPrompt[]>('/ats/prompts') })
}

export function useSavePrompts() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (prompts: Record<string, string | null>) =>
      apiFetch<SystemPrompt[]>('/ats/prompts', { method: 'PUT', body: JSON.stringify({ prompts }) }),
    onSuccess: (data) => queryClient.setQueryData(['ats-prompts'], data),
  })
}

export function useCompileBaseDocumentPreview() {
  return useMutation({
    mutationFn: (source: string) =>
      apiFetch<{ ok: boolean }>('/ats/documents/base/preview', { method: 'POST', body: JSON.stringify({ source }) }),
  })
}

export function baseDocumentPreviewUrl(version: number) {
  return `/api/ats/documents/base/preview.pdf?v=${version}`
}

export function useGenerateResume() {
  return useMutation({
    mutationFn: (payload: { job_description: string; admissibility_percent: number; discard_draft_id: number | null }) =>
      apiFetch<{ job_id: string }>('/ats/generate', { method: 'POST', body: JSON.stringify(payload) }),
  })
}

export function useSendChat(draftId: number | null) {
  return useMutation({
    mutationFn: (instruction: string) =>
      apiFetch<{ job_id: string }>(`/ats/drafts/${draftId}/chat`, {
        method: 'POST',
        body: JSON.stringify({ instruction }),
      }),
  })
}

export function useCancelJob() {
  return useMutation({
    mutationFn: (jobId: string) => apiFetch<void>(`/ats/jobs/${jobId}/cancel`, { method: 'POST' }),
  })
}

export function useJobStatus(jobId: string | null) {
  return useQuery({
    queryKey: ['ats-job', jobId],
    queryFn: () => apiFetch<JobStatus>(`/ats/jobs/${jobId}`),
    enabled: jobId !== null,
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 2000 : false),
  })
}

export function useDraft(draftId: number | null) {
  return useQuery({
    queryKey: ['ats-draft', draftId],
    queryFn: () => apiFetch<Draft>(`/ats/drafts/${draftId}`),
    enabled: draftId !== null,
  })
}

export function useDiscardDraft() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (draftId: number) => apiFetch<void>(`/ats/drafts/${draftId}`, { method: 'DELETE' }),
    onSuccess: (_data, draftId) => queryClient.removeQueries({ queryKey: ['ats-draft', draftId] }),
  })
}

export function draftPdfUrl(draftId: number) {
  return `/api/ats/drafts/${draftId}/pdf`
}

export function draftDocxUrl(draftId: number) {
  return `/api/ats/drafts/${draftId}/docx`
}
