/**
 * React Query hooks for the Resume Generator (`/api/ats`).
 *
 * Generating or refining a resume takes minutes, so those endpoints return a `job_id`;
 * {@link useJobStatus} polls it until the job leaves the `running` state, then the page
 * loads the resulting draft with {@link useDraft}.
 *
 * @packageDocumentation
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { Documents, Draft, JobStatus, SystemPrompt } from '../types/ats'

/** Query hook for the LaTeX template and the characteristics (knowledge-base) document. */
export function useDocuments() {
  return useQuery({ queryKey: ['ats-documents'], queryFn: () => apiFetch<Documents>('/ats/documents') })
}

/** Mutation that saves both knowledge-base documents (used by the debounced autosave). */
export function useSaveDocuments() {
  return useMutation({
    mutationFn: (payload: Documents) =>
      apiFetch<Documents>('/ats/documents', { method: 'PUT', body: JSON.stringify(payload) }),
  })
}

/** Query hook for the editable system prompts and their defaults. */
export function usePrompts() {
  return useQuery({ queryKey: ['ats-prompts'], queryFn: () => apiFetch<SystemPrompt[]>('/ats/prompts') })
}

/**
 * Mutation that saves custom prompts. A `null` value resets that prompt to its default.
 * The response replaces the cached prompt list, so no refetch is needed.
 */
export function useSavePrompts() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (prompts: Record<string, string | null>) =>
      apiFetch<SystemPrompt[]>('/ats/prompts', { method: 'PUT', body: JSON.stringify({ prompts }) }),
    onSuccess: (data) => queryClient.setQueryData(['ats-prompts'], data),
  })
}

/**
 * Mutation that compiles the LaTeX template with Tectonic on the server.
 * On success, load the PDF from {@link baseDocumentPreviewUrl}.
 */
export function useCompileBaseDocumentPreview() {
  return useMutation({
    mutationFn: (source: string) =>
      apiFetch<{ ok: boolean }>('/ats/documents/base/preview', { method: 'POST', body: JSON.stringify({ source }) }),
  })
}

/**
 * URL of the last compiled template preview.
 * @param version - Cache-buster; bump it after each successful compile.
 */
export function baseDocumentPreviewUrl(version: number) {
  return `/api/ats/documents/base/preview.pdf?v=${version}`
}

/**
 * Mutation that starts a generation job and resolves with its `job_id`.
 * `discard_draft_id` is deleted by the server only after the new draft is saved.
 */
export function useGenerateResume() {
  return useMutation({
    mutationFn: (payload: { job_description: string; admissibility_percent: number; discard_draft_id: number | null }) =>
      apiFetch<{ job_id: string }>('/ats/generate', { method: 'POST', body: JSON.stringify(payload) }),
  })
}

/**
 * Mutation that sends a chat instruction for a draft and resolves with the refine `job_id`.
 * @param draftId - Draft being edited; must be non-null when `mutate` is called.
 */
export function useSendChat(draftId: number | null) {
  return useMutation({
    mutationFn: (instruction: string) =>
      apiFetch<{ job_id: string }>(`/ats/drafts/${draftId}/chat`, {
        method: 'POST',
        body: JSON.stringify({ instruction }),
      }),
  })
}

/** Mutation that asks the server to stop a running generate/refine job. */
export function useCancelJob() {
  return useMutation({
    mutationFn: (jobId: string) => apiFetch<void>(`/ats/jobs/${jobId}/cancel`, { method: 'POST' }),
  })
}

/**
 * Poll a background job every 2 s while it is `running`; polling stops once it finishes.
 * A 404 means the server restarted and the in-memory job is gone.
 * @param jobId - Job to watch, or `null` to disable the query.
 */
export function useJobStatus(jobId: string | null) {
  return useQuery({
    queryKey: ['ats-job', jobId],
    queryFn: () => apiFetch<JobStatus>(`/ats/jobs/${jobId}`),
    enabled: jobId !== null,
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 2000 : false),
  })
}

/**
 * Query hook for a draft (LaTeX, structured JSON, ATS score, chat history).
 * @param draftId - Draft to load, or `null` to disable the query.
 */
export function useDraft(draftId: number | null) {
  return useQuery({
    queryKey: ['ats-draft', draftId],
    queryFn: () => apiFetch<Draft>(`/ats/drafts/${draftId}`),
    enabled: draftId !== null,
  })
}

/** Mutation that deletes a draft and drops it from the cache. */
export function useDiscardDraft() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (draftId: number) => apiFetch<void>(`/ats/drafts/${draftId}`, { method: 'DELETE' }),
    onSuccess: (_data, draftId) => queryClient.removeQueries({ queryKey: ['ats-draft', draftId] }),
  })
}

/** URL that serves a draft's compiled PDF inline. */
export function draftPdfUrl(draftId: number) {
  return `/api/ats/drafts/${draftId}/pdf`
}

/** URL that serves a draft's DOCX. */
export function draftDocxUrl(draftId: number) {
  return `/api/ats/drafts/${draftId}/docx`
}
