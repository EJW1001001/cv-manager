import { describe, expect, it } from 'vitest'

import { ApiError } from '../api/client'
import { authErrorMessage, isRateLimited, safeRedirectPath, validateEmail, validateNewPassword } from './authValidation'

describe('validation', () => {
  it('validates email', () => {
    expect(validateEmail('')).not.toBeNull()
    expect(validateEmail('nope')).not.toBeNull()
    expect(validateEmail(' a@b.co ')).toBeNull()
  })

  it('requires 10+ character passwords', () => {
    expect(validateNewPassword('123456789')).not.toBeNull()
    expect(validateNewPassword('1234567890')).toBeNull()
  })
})

describe('authErrorMessage', () => {
  it('maps stable codes', () => {
    expect(authErrorMessage(new ApiError(401, 'invalid_credentials'))).toMatch(/incorrect/i)
    expect(authErrorMessage(new ApiError(409, 'email_taken'))).toMatch(/already exists/i)
    expect(authErrorMessage(new ApiError(400, 'weak_password'))).toMatch(/weak/i)
    expect(authErrorMessage(new ApiError(429, 'rate_limited', 5))).toMatch(/too many/i)
  })

  it('detects rate limiting', () => {
    expect(isRateLimited(new ApiError(429, 'x'))).toBe(true)
    expect(isRateLimited(new ApiError(401, 'invalid_credentials'))).toBe(false)
  })
})

describe('safeRedirectPath', () => {
  it('allows in-app paths only', () => {
    expect(safeRedirectPath('/applications?x=1')).toBe('/applications?x=1')
    expect(safeRedirectPath('//evil.com')).toBe('/')
    expect(safeRedirectPath('https://evil.com')).toBe('/')
    expect(safeRedirectPath('/login')).toBe('/')
    expect(safeRedirectPath(undefined)).toBe('/')
  })
})
