import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'

import { useLogin, useMe } from '../../api/auth'
import { AuthCard, FormError, TextField } from '../../components/auth/AuthForm'
import { submitButtonClass, useCountdown } from '../../components/auth/authUi'
import { authErrorMessage, isRateLimited, safeRedirectPath, validateEmail } from '../../utils/authValidation'

export default function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { data: user } = useMe()
  const login = useLogin()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [emailError, setEmailError] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)

  const from = safeRedirectPath((location.state as { from?: unknown } | null)?.from)
  const limited = isRateLimited(login.error) ? login.error : null
  const secondsLeft = useCountdown(limited ? (limited.retryAfter ?? 0) : null, login.error)

  if (user && !login.isPending) return <Navigate to={from} replace />

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const emailProblem = validateEmail(email)
    const passwordProblem = password ? null : 'Enter your password.'
    setEmailError(emailProblem)
    setPasswordError(passwordProblem)
    if (emailProblem || passwordProblem) return
    login.mutate(
      { email: email.trim().toLowerCase(), password },
      { onSuccess: () => navigate(from, { replace: true }) },
    )
  }

  const blocked = login.isPending || secondsLeft > 0
  const formError = login.error
    ? authErrorMessage(login.error) + (secondsLeft > 0 ? ` Try again in ${secondsLeft}s.` : '')
    : null

  return (
    <AuthCard title="Sign in">
      <form onSubmit={handleSubmit} noValidate>
        <TextField id="email" label="Email" type="email" value={email} onChange={setEmail} autoComplete="username" error={emailError} autoFocus />
        <TextField id="password" label="Password" type="password" value={password} onChange={setPassword} autoComplete="current-password" error={passwordError} />
        <FormError message={formError} />
        <button type="submit" disabled={blocked} className={`${submitButtonClass} mt-2`}>
          {login.isPending ? 'Signing in…' : secondsLeft > 0 ? `Wait ${secondsLeft}s` : 'Sign in'}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-text-secondary">
        No account?{' '}
        <Link to="/register" state={location.state} className="font-semibold text-btn-primary underline">
          Create one
        </Link>
      </p>
    </AuthCard>
  )
}
