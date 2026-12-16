import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiFetch, apiPostForm, ApiError, errorDetail } from './client'

function mockFetch(status: number, body: string) {
  const fetchMock = vi.fn(async () => new Response(status === 204 ? null : body, { status }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('errorDetail', () => {
  it('extracts FastAPI detail strings', () => {
    expect(errorDetail('{"detail":"Draft not found"}')).toBe('Draft not found')
  })

  it('keeps non-JSON and non-string details as-is', () => {
    expect(errorDetail('Bad Gateway')).toBe('Bad Gateway')
    const validation = '{"detail":[{"loc":["body"],"msg":"field required"}]}'
    expect(errorDetail(validation)).toBe(validation)
  })
})

describe('apiFetch', () => {
  it('prefixes /api and parses JSON', async () => {
    const fetchMock = mockFetch(200, '[{"id":1}]')
    await expect(apiFetch('/applications')).resolves.toEqual([{ id: 1 }])
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/applications',
      expect.objectContaining({ credentials: 'same-origin', headers: expect.any(Object) }),
    )
  })

  it('returns undefined for 204', async () => {
    mockFetch(204, '')
    await expect(apiFetch('/applications/1', { method: 'DELETE' })).resolves.toBeUndefined()
  })

  it('throws ApiError with status and detail message', async () => {
    mockFetch(404, '{"detail":"Job not found"}')
    const error = await apiFetch('/ats/jobs/x').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(404)
    expect((error as ApiError).message).toBe('Job not found')
  })
})

describe('apiPostForm', () => {
  it('posts the FormData without forcing a JSON content type', async () => {
    const fetchMock = mockFetch(201, '{"id":7}')
    const form = new FormData()
    form.append('company', 'Acme')
    await expect(apiPostForm('/applications', form)).resolves.toEqual({ id: 7 })
    expect(fetchMock).toHaveBeenCalledWith('/api/applications', {
      method: 'POST',
      body: form,
      credentials: 'same-origin',
      headers: {},
    })
  })

  it('throws ApiError on failure', async () => {
    mockFetch(502, '{"detail":"DeepSeek is down"}')
    await expect(apiPostForm('/applications/analyze', new FormData())).rejects.toThrow('DeepSeek is down')
  })
})
