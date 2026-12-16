/**
 * Authentication hooks (`/api/auth/*`): session lookup, login, register, logout and
 * password change. The session itself is an HttpOnly cookie managed by the browser.
 *
 * Cache invalidation lives here: any change of identity drops every other cached query
 * so one user's data can never be shown to the next.
 *
 * @packageDocumentation
 */
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { apiFetch, ApiError } from './client'
import type { User } from '../types/auth'

/** Query key holding the current user (`null` when signed out). */
export const ME_KEY = ['auth', 'me'] as const

/** Fetch the current user; a 401 means "signed out" and resolves to `null`. */
export async function fetchMe(): Promise<User | null> {
  try {
    return await apiFetch<User>('/auth/me')
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

/** Forget all cached data and mark the session as signed out. */
export function resetSession(queryClient: QueryClient): void {
  queryClient.clear()
  queryClient.setQueryData(ME_KEY, null)
}

/** Query hook for the current user. `data === null` means not signed in. */
export function useMe() {
  return useQuery({ queryKey: ME_KEY, queryFn: fetchMe, retry: false, staleTime: 5 * 60 * 1000 })
}

function storeUser(queryClient: QueryClient, user: User): void {
  queryClient.clear()
  queryClient.setQueryData(ME_KEY, user)
}

export interface Credentials {
  email: string
  password: string
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Credentials) =>
      apiFetch<User>('/auth/login', { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: (user) => storeUser(queryClient, user),
  })
}

export function useRegister() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Credentials & { display_name?: string }) =>
      apiFetch<User>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
    onSuccess: (user) => storeUser(queryClient, user),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => apiFetch<void>('/auth/logout', { method: 'POST' }),
    // Even if the request fails (e.g. already expired), the UI must leave the session.
    onSettled: () => resetSession(queryClient),
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      apiFetch<void>('/auth/change-password', { method: 'POST', body: JSON.stringify(body) }),
  })
}
