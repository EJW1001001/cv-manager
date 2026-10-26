import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch, ApiError } from './client'
import type { Application, ApplicationDraft, ApplicationUpdatePayload } from '../types/application'

const LIST_KEY = ['applications']

export function fetchApplications() {
  return apiFetch<Application[]>('/applications')
}

export function useApplications() {
  return useQuery({ queryKey: LIST_KEY, queryFn: fetchApplications })
}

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

export function useDeleteApplication() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/applications/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

export function useAnalyzeApplication() {
  return useMutation({
    mutationFn: async (formData: FormData) => {
      const response = await fetch('/api/applications/analyze', {
        method: 'POST',
        body: formData,
      })
      if (!response.ok) {
        const text = await response.text().catch(() => response.statusText)
        throw new ApiError(response.status, text || response.statusText)
      }
      return response.json() as Promise<ApplicationDraft>
    },
  })
}

export function useCreateApplication() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (formData: FormData) => {
      const response = await fetch('/api/applications', {
        method: 'POST',
        body: formData,
      })
      if (!response.ok) {
        const text = await response.text().catch(() => response.statusText)
        throw new ApiError(response.status, text || response.statusText)
      }
      return response.json() as Promise<Application>
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

export function useUploadResume() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, file }: { id: number; file: File }) => {
      const formData = new FormData()
      formData.append('file', file)
      const response = await fetch(`/api/applications/${id}/resume`, {
        method: 'POST',
        body: formData,
      })
      if (!response.ok) {
        const text = await response.text().catch(() => response.statusText)
        throw new ApiError(response.status, text || response.statusText)
      }
      return response.json()
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  })
}

export function resumeDownloadUrl(id: number) {
  return `/api/applications/${id}/resume`
}
