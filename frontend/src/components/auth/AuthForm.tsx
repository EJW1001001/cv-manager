import type { ReactNode } from 'react'

/** Shared layout for the login and register pages. */
export function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-bg-main px-4 text-text-primary">
      <div className="w-full max-w-sm rounded-2xl border border-border bg-card p-6 shadow-sm">
        <h1 className="mb-4 text-2xl font-extrabold">{title}</h1>
        {children}
      </div>
    </div>
  )
}

interface TextFieldProps {
  id: string
  label: string
  type: 'text' | 'email' | 'password'
  value: string
  onChange: (value: string) => void
  autoComplete: 'username' | 'current-password' | 'new-password' | 'name'
  error?: string | null
  hint?: string
  autoFocus?: boolean
}

/** Labelled input; the error is announced and linked through `aria-describedby`. */
export function TextField({ id, label, type, value, onChange, autoComplete, error, hint, autoFocus }: TextFieldProps) {
  const describedBy = [error ? `${id}-error` : null, hint ? `${id}-hint` : null].filter(Boolean).join(' ')
  return (
    <div className="mb-3">
      <label htmlFor={id} className="mb-1 block text-sm font-semibold">
        {label}
      </label>
      <input
        id={id}
        name={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete={autoComplete}
        autoFocus={autoFocus}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className="w-full rounded-lg border border-border bg-white px-3 py-2 text-sm outline-none focus:border-btn-primary focus:ring-2 focus:ring-btn-primary/30"
      />
      {hint ? (
        <p id={`${id}-hint`} className="mt-1 text-xs text-text-secondary">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="mt-1 text-xs font-semibold text-error">
          {error}
        </p>
      ) : null}
    </div>
  )
}

/** Live region for form-level errors (screen readers announce changes). */
export function FormError({ message }: { message: string | null }) {
  return (
    <div aria-live="assertive" role="alert" className="min-h-5 text-sm font-semibold text-error">
      {message}
    </div>
  )
}
