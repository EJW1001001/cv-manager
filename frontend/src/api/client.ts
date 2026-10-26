/**
 * Minimal fetch wrapper shared by every API module.
 *
 * All requests go to relative `/api/...` URLs: in development Vite proxies them to the
 * FastAPI server on port 8000 (see `vite.config.ts`), so no base URL or CORS setup is
 * needed in the browser.
 *
 * @packageDocumentation
 */

/**
 * Error thrown for any non-2xx response.
 *
 * FastAPI reports errors as `{"detail": "..."}`; that text is used as the `message` so
 * components can show `error.message` directly. Validation errors (422) have a list as
 * `detail`, in which case the raw body is kept.
 */
export class ApiError extends Error {
  /** HTTP status code, e.g. `404` when a background job no longer exists. */
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** Extract FastAPI's `detail` string from an error body, falling back to the raw text. */
export function errorDetail(body: string): string {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown }
    if (typeof parsed.detail === 'string') return parsed.detail
  } catch {
    // Not JSON (e.g. a proxy error page): use the text as-is.
  }
  return body
}

async function throwIfNotOk(response: Response): Promise<void> {
  if (response.ok) return
  const text = await response.text().catch(() => response.statusText)
  throw new ApiError(response.status, errorDetail(text) || response.statusText)
}

/**
 * Send a JSON request to the backend and parse the JSON response.
 *
 * @typeParam T - Expected response body type (not validated at runtime).
 * @param path - Path below `/api`, e.g. `'/applications'`.
 * @param init - Standard fetch options; `body` should already be a JSON string.
 * @returns The parsed body, or `undefined` for `204 No Content`.
 * @throws {@link ApiError} on any non-2xx status.
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  await throwIfNotOk(response)

  if (response.status === 204) {
    return undefined as T
  }

  return response.json() as Promise<T>
}

/**
 * POST a multipart form (file uploads) and parse the JSON response.
 *
 * Separate from {@link apiFetch} because the browser must set the multipart
 * `Content-Type` (with its boundary) itself.
 *
 * @throws {@link ApiError} on any non-2xx status.
 */
export async function apiPostForm<T>(path: string, formData: FormData): Promise<T> {
  const response = await fetch(`/api${path}`, { method: 'POST', body: formData })
  await throwIfNotOk(response)
  return response.json() as Promise<T>
}
