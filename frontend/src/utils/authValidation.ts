/**
 * Client-side validation and error wording for the auth forms.
 *
 * The server stays the authority (it re-validates everything); these checks only give
 * immediate feedback before a round trip.
 *
 * @packageDocumentation
 */
import { ApiError } from '../api/client'

/** Minimum password length required by the contract. */
export const MIN_PASSWORD_LENGTH = 10

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** Return an error message for an invalid email, or `null` when it looks valid. */
export function validateEmail(email: string): string | null {
  const value = email.trim()
  if (!value) return 'Enter your email.'
  if (!EMAIL_RE.test(value)) return 'Enter a valid email address.'
  return null
}

/** Return an error message for a too-short password, or `null`. */
export function validateNewPassword(password: string): string | null {
  if (!password) return 'Enter a password.'
  if (password.length < MIN_PASSWORD_LENGTH) {
    return `Use at least ${MIN_PASSWORD_LENGTH} characters.`
  }
  return null
}

/** Map an API failure to user-facing text using the stable error codes. */
export function authErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Something went wrong. Please try again.'
  switch (error.message) {
    case 'invalid_credentials':
      return 'Incorrect email or password.'
    case 'email_taken':
      return 'An account with this email already exists.'
    case 'weak_password':
      return `That password is too weak. Use at least ${MIN_PASSWORD_LENGTH} characters.`
    case 'rate_limited':
      return 'Too many attempts. Please wait before trying again.'
    default:
      if (error.status === 429) return 'Too many attempts. Please wait before trying again.'
      if (error.status >= 500) return 'The server had a problem. Please try again later.'
      return error.message || 'Something went wrong. Please try again.'
  }
}

/** True when the error is a rate-limit answer (429 or the `rate_limited` code). */
export function isRateLimited(error: unknown): error is ApiError {
  return error instanceof ApiError && (error.status === 429 || error.message === 'rate_limited')
}

/**
 * Only follow same-app absolute paths after login, so a crafted `from` can never
 * redirect to another site or back to the auth pages.
 */
export function safeRedirectPath(from: unknown): string {
  if (typeof from !== 'string') return '/'
  if (!from.startsWith('/') || from.startsWith('//') || from.includes('\\')) return '/'
  if (from === '/login' || from === '/register') return '/'
  return from
}
