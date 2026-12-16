/** Authenticated user as returned by `/api/auth/*` (see `.claude/AUTH_CONTRACT.md`). */
export interface User {
  id: number
  email: string
  display_name: string | null
  created_at: string
}

/** Stable error codes the backend puts in `{ detail }`. */
export type AuthErrorCode = 'invalid_credentials' | 'email_taken' | 'weak_password' | 'rate_limited'
