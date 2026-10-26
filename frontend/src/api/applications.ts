/**
 * React Query hooks for the application tracker (`/api/applications`).
 *
 * Every mutation that changes the list invalidates the `['applications']` query so the
 * Applications table refreshes automatically.
 *
 * @packageDocumentation
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch, apiPostForm } from './client'
import type { Application, ApplicationDraft, ApplicationUpdatePayload } from '../types/application'

const LIST_KEY = ['applications']

/** Result of attaching a resume file to an application. */
export interface ResumeAttached {
  resume_id: number
  resume_filename: string
  resume_filepath: string
}

/** Fetch all applications, newest `date_sent` first. */
export function fetchApplications() {
  return apiFetch<Application[]>('/applications')
}

/** Query hook for the full application list. */
export function useApplications() {
  return useQuery({ queryKey: LIST_KEY, queryFn: fetchApplications })
}

/** Mutation that replaces all editable fields of an application (`PUT`). */
export function useUpdateApplication() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: ApplicationUpdatePayload }) =>
      apiFetch<Application>(`/applications/${id}`, {
        method: 'PUT',
        body: JSON.stringify(payload),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

/** Mutation that deletes an application (and its resume file if no longer used). */
export function useDeleteApplication() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/applications/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

/**
 * Mutation that asks DeepSeek to pre-fill the Add Application form.
 *
 * The form data carries `job_description`, optional `job_url` and optional `file` (CV).
 * Nothing is saved; the result is a draft for the user to review.
 */
export function useAnalyzeApplication() {
  return useMutation({
    mutationFn: (formData: FormData) => apiPostForm<ApplicationDraft>('/applications/analyze', formData),
  })
}

/** Mutation that creates an application from a multipart form (optional resume `file`). */
export function useCreateApplication() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (formData: FormData) => apiPostForm<Application>('/applications', formData),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

/** Mutation that uploads a resume file and links it to an existing application. */
export function useUploadResume() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, file }: { id: number; file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      return apiPostForm<ResumeAttached>(`/applications/${id}/resume`, formData)
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

/** URL that serves an application's resume inline (for links / iframes). */
export function resumeDownloadUrl(id: number) {
  return `/api/applications/${id}/resume`
}
