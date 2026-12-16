import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'

import { useMe, useRegister } from '../../api/auth'
import { AuthCard, FormError, TextField } from '../../components/auth/AuthForm'
import { submitButtonClass, useCountdown } from '../../components/auth/authUi'
import {
  MIN_PASSWORD_LENGTH,
  authErrorMessage,
  isRateLimited,
  safeRedirectPath,
  validateEmail,
  validateNewPassword,
} from '../../utils/authValidation'

export default function RegisterPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { data: user } = useMe()
  const register = useRegister()
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [emailError, setEmailError] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)

  const from = safeRedirectPath((location.state as { from?: unknown } | null)?.from)
  const limited = isRateLimited(register.error) ? register.error : null
  const secondsLeft = useCountdown(limited ? (limited.retryAfter ?? 0) : null, register.error)

  if (user && !register.isPending) return <Navigate to={from} replace />

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const emailProblem = validateEmail(email)
    const passwordProblem = validateNewPassword(password)
    setEmailError(emailProblem)
    setPasswordError(passwordProblem)
    if (emailProblem || passwordProblem) return
    const name = displayName.trim()
    register.mutate(
      { email: email.trim().toLowerCase(), password, ...(name ? { display_name: name } : {}) },
      { onSuccess: () => navigate(from, { replace: true }) },
    )
  }

  const blocked = register.isPending || secondsLeft > 0
  const formError = register.error
    ? authErrorMessage(register.error) + (secondsLeft > 0 ? ` Try again in ${secondsLeft}s.` : '')
    : null

  return (
    <AuthCard title="Create account">
      <form onSubmit={handleSubmit} noValidate>
        <TextField id="display_name" label="Name (optional)" type="text" value={displayName} onChange={setDisplayName} autoComplete="name" autoFocus />
        <TextField id="email" label="Email" type="email" value={email} onChange={setEmail} autoComplete="username" error={emailError} />
        <TextField
          id="password"
          label="Password"
          type="password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          error={passwordError}
          hint={`At least ${MIN_PASSWORD_LENGTH} characters.`}
        />
        <FormError message={formError} />
        <button type="submit" disabled={blocked} className={`${submitButtonClass} mt-2`}>
          {register.isPending ? 'Creating…' : secondsLeft > 0 ? `Wait ${secondsLeft}s` : 'Create account'}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-text-secondary">
        Already have an account?{' '}
        <Link to="/login" state={location.state} className="font-semibold text-btn-primary underline">
          Sign in
        </Link>
      </p>
    </AuthCard>
  )
}
