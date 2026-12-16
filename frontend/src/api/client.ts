/**
 * Minimal fetch wrapper shared by every API module.
 *
 * All requests go to relative `/api/...` URLs: in development Vite proxies them to the
 * FastAPI server on port 8000 (see `vite.config.ts`), so no base URL or CORS setup is
 * needed in the browser. Requests carry the session cookie (`credentials: 'same-origin'`);
 * mutations also send the `X-CSRF-Token` header copied from the readable `cvm_csrf` cookie
 * (double submit). The session token itself is HttpOnly and never visible to this code.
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
  /** Seconds from the `Retry-After` header (429 responses), when present. */
  retryAfter: number | null

  constructor(status: number, message: string, retryAfter: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.retryAfter = retryAfter
  }
}

const CSRF_COOKIE = 'cvm_csrf'
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])
/** Auth endpoints whose 401 is an expected answer, not an expired session. */
const AUTH_PROBE_PATHS = ['/auth/login', '/auth/register', '/auth/me']

type UnauthorizedHandler = () => void
let unauthorizedHandler: UnauthorizedHandler | null = null

/** Register the callback run when a protected request answers 401 (clear cache, go to /login). */
export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

/** Read the (non-HttpOnly) CSRF cookie, or `null` when absent. */
export function readCsrfToken(): string | null {
  if (typeof document === 'undefined') return null
  for (const part of document.cookie.split(';')) {
    const [name, ...rest] = part.trim().split('=')
    if (name === CSRF_COOKIE) return decodeURIComponent(rest.join('='))
  }
  return null
}

function csrfHeaders(method: string | undefined): Record<string, string> {
  if (SAFE_METHODS.has((method ?? 'GET').toUpperCase())) return {}
  const token = readCsrfToken()
  return token ? { 'X-CSRF-Token': token } : {}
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

async function throwIfNotOk(response: Response, path: string): Promise<void> {
  if (response.ok) return
  const text = await response.text().catch(() => response.statusText)
  if (response.status === 401 && !AUTH_PROBE_PATHS.some((p) => path.startsWith(p))) {
    unauthorizedHandler?.()
  }
  const retry = Number.parseInt(response.headers.get('Retry-After') ?? '', 10)
  throw new ApiError(
    response.status,
    errorDetail(text) || response.statusText,
    Number.isFinite(retry) && retry >= 0 ? retry : null,
  )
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
    credentials: 'same-origin',
    ...init,
    headers: { 'Content-Type': 'application/json', ...csrfHeaders(init?.method), ...init?.headers },
  })
  await throwIfNotOk(response, path)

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
  const response = await fetch(`/api${path}`, {
    method: 'POST',
    body: formData,
    credentials: 'same-origin',
    headers: csrfHeaders('POST'),
  })
  await throwIfNotOk(response, path)
  return response.json() as Promise<T>
}
