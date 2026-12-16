// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import LoginPage from './LoginPage'
import RegisterPage from '../register/RegisterPage'

type Reply = { status: number; body?: unknown; headers?: Record<string, string> }
let routes: Record<string, Reply>
let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  routes = { 'GET /api/auth/me': { status: 401, body: { detail: 'not_authenticated' } } }
  fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const reply = routes[`${init?.method ?? 'GET'} ${url}`] ?? { status: 404, body: { detail: 'nf' } }
    return new Response(reply.status === 204 ? null : JSON.stringify(reply.body ?? {}), {
      status: reply.status,
      headers: reply.headers,
    })
  })
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function renderAt(path: string, state?: unknown) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[{ pathname: path, state }]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="*" element={<div>HOME {path}</div>} />
          <Route path="/applications" element={<div>APPLICATIONS PAGE</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const user = { id: 1, email: 'a@b.co', display_name: null, created_at: '2026-01-01' }

describe('LoginPage', () => {
  it('uses password-manager autocomplete attributes and labels', () => {
    renderAt('/login')
    expect(screen.getByLabelText('Email').getAttribute('autocomplete')).toBe('username')
    expect(screen.getByLabelText('Password').getAttribute('autocomplete')).toBe('current-password')
  })

  it('validates before calling the API', async () => {
    renderAt('/login')
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter your email.')).toBeTruthy()
    expect(fetchMock.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === 'POST')).toBe(false)
  })

  it('shows invalid_credentials in an alert region', async () => {
    routes['POST /api/auth/login'] = { status: 401, body: { detail: 'invalid_credentials' } }
    renderAt('/login')
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@b.co' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'whatever' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    const alert = await screen.findByText('Incorrect email or password.')
    expect(alert.closest('[aria-live]')).not.toBeNull()
  })

  it('redirects to the original route after login', async () => {
    routes['POST /api/auth/login'] = { status: 200, body: user }
    renderAt('/login', { from: '/applications' })
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'A@B.co' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'whatever' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('APPLICATIONS PAGE')).toBeTruthy()
    const post = fetchMock.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === 'POST')!
    expect(JSON.parse((post[1] as RequestInit).body as string).email).toBe('a@b.co')
  })

  it('counts down Retry-After on 429', async () => {
    routes['POST /api/auth/login'] = { status: 429, body: { detail: 'rate_limited' }, headers: { 'Retry-After': '3' } }
    renderAt('/login')
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@b.co' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'whatever' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    const waiting = await screen.findByRole('button', { name: 'Wait 3s' })
    expect((waiting as HTMLButtonElement).disabled).toBe(true)
    await waitFor(() => expect(screen.getByRole('button', { name: /Wait [12]s/ })).toBeTruthy(), { timeout: 2500 })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in' })).toBeTruthy(), { timeout: 4500 })
  }, 10000)
})

describe('RegisterPage', () => {
  it('rejects short passwords client-side', async () => {
    renderAt('/register')
    expect(screen.getByLabelText('Password').getAttribute('autocomplete')).toBe('new-password')
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@b.co' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'short' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('Use at least 10 characters.')).toBeTruthy()
  })

  it('shows email_taken', async () => {
    routes['POST /api/auth/register'] = { status: 409, body: { detail: 'email_taken' } }
    renderAt('/register')
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@b.co' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'longenough123' } })
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
    })
    expect(await screen.findByText('An account with this email already exists.')).toBeTruthy()
  })
})
