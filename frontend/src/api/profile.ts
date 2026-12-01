/**
 * Candidate profile (`/api/profile`), edited in the Resume Viewer and stored in the database.
 *
 * @packageDocumentation
 */
import { useSyncExternalStore } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import type { QueryClient } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { ProfileSectionData } from '../types/profile'

/** Profile grouped by section id (`personal_information`, `education`, ...). */
export type ProfileData = Record<string, unknown>

interface ProfileDocument {
  sections: ProfileSectionData[]
}

const SECTIONS_KEY = ['profile-sections']
const SAVE_DELAY_MS = 600

/** Fetch the candidate profile. */
export function fetchProfile() {
  return apiFetch<ProfileData>('/profile')
}

/** Query hook for the candidate profile. */
export function useProfile() {
  return useQuery({ queryKey: ['profile'], queryFn: fetchProfile })
}

export type SaveStatus = 'idle' | 'saving' | 'saved' | 'error'

// The saver lives outside React so a pending change is still written after the user
// switches to another page.
let pending: ProfileDocument | null = null
let timer: ReturnType<typeof setTimeout> | undefined
let inFlight = false
let status: SaveStatus = 'idle'
let client: QueryClient | null = null
const listeners = new Set<() => void>()

function setStatus(next: SaveStatus) {
  status = next
  listeners.forEach((listener) => listener())
}

function put(document: ProfileDocument, keepalive = false) {
  return apiFetch<ProfileDocument>('/profile/sections', {
    method: 'PUT',
    body: JSON.stringify(document),
    keepalive,
  })
}

// One request at a time, so an older version can never overwrite a newer one.
async function flush() {
  clearTimeout(timer)
  if (inFlight || !pending) return
  const document = pending
  pending = null
  inFlight = true
  setStatus('saving')
  try {
    await put(document)
    inFlight = false
    if (pending) {
      void flush()
    } else {
      setStatus('saved')
      void client?.invalidateQueries({ queryKey: ['profile'] })
    }
  } catch {
    inFlight = false
    pending ??= document
    setStatus('error')
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('beforeunload', (event) => {
    if (!pending && !inFlight) return
    if (pending) put(pending, true).catch(() => {})
    event.preventDefault()
  })
}

/**
 * The editable profile. `save` updates the screen at once and writes to the database
 * shortly after; `status` reports whether that write has finished.
 */
export function useProfileEditor() {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: SECTIONS_KEY,
    queryFn: () => apiFetch<ProfileDocument>('/profile/sections'),
    // The cache holds unsaved edits, so it must not be refetched or dropped.
    staleTime: Infinity,
    gcTime: Infinity,
  })
  const saveStatus = useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => status,
  )

  function save(update: (sections: ProfileSectionData[]) => ProfileSectionData[]) {
    const current = queryClient.getQueryData<ProfileDocument>(SECTIONS_KEY)
    if (!current) return
    const next = { sections: update(current.sections) }
    queryClient.setQueryData(SECTIONS_KEY, next)
    client = queryClient
    pending = next
    setStatus('saving')
    clearTimeout(timer)
    timer = setTimeout(() => void flush(), SAVE_DELAY_MS)
  }

  return {
    sections: query.data?.sections,
    isLoading: query.isLoading,
    error: query.error,
    status: saveStatus,
    save,
    retry: () => void flush(),
  }
}

/**
 * File name for a downloaded resume PDF: `"<full name> CV.pdf"` from the profile, or
 * `"Resume.pdf"` while the profile is loading or has no name. Mirrors the backend's
 * `resume_pdf_filename()` so both download paths agree.
 */
export function resumePdfFilename(profile: ProfileData | undefined): string {
  const info = profile?.personal_information as { full_name?: unknown } | undefined
  const name = typeof info?.full_name === 'string' ? info.full_name.trim() : ''
  return name ? `${name} CV.pdf` : 'Resume.pdf'
}
