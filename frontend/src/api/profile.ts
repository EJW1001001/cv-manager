/**
 * Candidate profile (`/api/profile`), shown read-only in the Resume Viewer.
 *
 * The server returns `storage/profile.json`, or the empty `profile.example.json` when
 * the real file has not been created yet.
 *
 * @packageDocumentation
 */
import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'

/** Free-form profile JSON grouped by section (`personal_information`, `education`, ...). */
export type ProfileData = Record<string, unknown>

/** Fetch the candidate profile. */
export function fetchProfile() {
  return apiFetch<ProfileData>('/profile')
}

/** Query hook for the candidate profile. */
export function useProfile() {
  return useQuery({ queryKey: ['profile'], queryFn: fetchProfile })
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
