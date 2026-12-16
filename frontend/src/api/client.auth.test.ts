// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch, apiPostForm, ApiError, readCsrfToken, setUnauthorizedHandler } from './client'

function mockFetch(status: number, body = '', headers: Record<string, string> = {}) {
  const fetchMock = vi.fn(async () => new Response(status === 204 ? null : body, { status, headers }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function sentHeaders(fetchMock: ReturnType<typeof mockFetch>): Record<string, string> {
  const calls = fetchMock.mock.calls as unknown as [string, RequestInit][]
  return calls[0][1].headers as Record<string, string>
}

beforeEach(() => {
  document.cookie = 'cvm_csrf=tok%20123; path=/'
})

afterEach(() => {
  vi.unstubAllGlobals()
  setUnauthorizedHandler(null)
  document.cookie = 'cvm_csrf=; path=/; max-age=0'
})

describe('CSRF header', () => {
  it('reads the cvm_csrf cookie', () => {
    expect(readCsrfToken()).toBe('tok 123')
  })

  it.each(['POST', 'PUT', 'PATCH', 'DELETE'])('is sent on %s', async (method) => {
    const fetchMock = mockFetch(200, '{}')
    await apiFetch('/applications/1', { method })
    expect(sentHeaders(fetchMock)['X-CSRF-Token']).toBe('tok 123')
    expect(sentHeaders(fetchMock)['Content-Type']).toBe('application/json')
  })

  it('is not sent on GET', async () => {
    const fetchMock = mockFetch(200, '[]')
    await apiFetch('/applications')
    expect(sentHeaders(fetchMock)['X-CSRF-Token']).toBeUndefined()
  })

  it('is sent on multipart uploads', async () => {
    const fetchMock = mockFetch(201, '{}')
    await apiPostForm('/applications', new FormData())
    expect(sentHeaders(fetchMock)['X-CSRF-Token']).toBe('tok 123')
  })
})

describe('401 handling', () => {
  it('calls the global handler for protected routes', async () => {
    mockFetch(401, '{"detail":"not_authenticated"}')
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    await expect(apiFetch('/applications')).rejects.toBeInstanceOf(ApiError)
    expect(handler).toHaveBeenCalledOnce()
  })

  it.each(['/auth/login', '/auth/me', '/auth/register'])('does not call it for %s', async (path) => {
    mockFetch(401, '{"detail":"invalid_credentials"}')
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    await expect(apiFetch(path, { method: 'POST' })).rejects.toThrow('invalid_credentials')
    expect(handler).not.toHaveBeenCalled()
  })

  it('exposes Retry-After on 429', async () => {
    mockFetch(429, '{"detail":"rate_limited"}', { 'Retry-After': '30' })
    const error = await apiFetch('/auth/login', { method: 'POST' }).catch((e: unknown) => e)
    expect((error as ApiError).retryAfter).toBe(30)
  })
})
