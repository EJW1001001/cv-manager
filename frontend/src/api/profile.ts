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
