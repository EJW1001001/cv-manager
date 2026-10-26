import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'

export type ProfileData = Record<string, unknown>

export function fetchProfile() {
  return apiFetch<ProfileData>('/profile')
}

export function useProfile() {
  return useQuery({ queryKey: ['profile'], queryFn: fetchProfile })
}
