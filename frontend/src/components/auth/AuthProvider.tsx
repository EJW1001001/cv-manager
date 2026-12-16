import { useEffect, type ReactNode } from 'react'
import { Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'

import { resetSession, useMe } from '../../api/auth'
import { setUnauthorizedHandler } from '../../api/client'

/**
 * Installs the global 401 handler: drop every cached query and send the user to /login,
 * remembering the page they were on. Must live inside both the router and the query client.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    setUnauthorizedHandler(() => {
      resetSession(queryClient)
      const from = `${location.pathname}${location.search}`
      navigate('/login', { replace: true, state: { from } })
    })
    return () => setUnauthorizedHandler(null)
  }, [queryClient, navigate, location.pathname, location.search])

  return children
}

/** Route guard: renders child routes only with a valid session, else redirects to /login. */
export function RequireAuth() {
  const { data: user, isLoading, isError, refetch } = useMe()
  const location = useLocation()

  if (isLoading) {
    return (
      <div role="status" className="p-6 text-text-secondary">
        Loading…
      </div>
    )
  }
  if (isError) {
    return (
      <div role="alert" className="p-6 text-error">
        Could not reach the server.{' '}
        <button type="button" onClick={() => void refetch()} className="underline">
          Retry
        </button>
      </div>
    )
  }
  if (!user) {
    const from = `${location.pathname}${location.search}`
    return <Navigate to="/login" replace state={{ from }} />
  }
  return <Outlet />
}
