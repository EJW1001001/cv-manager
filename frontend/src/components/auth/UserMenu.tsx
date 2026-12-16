import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { KeyRound, LogOut, UserRound } from 'lucide-react'

import { useChangePassword, useLogout, useMe } from '../../api/auth'
import { authErrorMessage, validateNewPassword } from '../../utils/authValidation'
import { FormError, TextField } from './AuthForm'
import { submitButtonClass } from './authUi'

/** Header menu: shows who is signed in, offers logout and password change. */
export default function UserMenu() {
  const { data: user } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [changing, setChanging] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    const onClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onClick)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onClick)
    }
  }, [open])

  if (!user) return null
  const label = user.display_name || user.email

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-2 rounded-full px-3 py-2 text-sm font-semibold text-text-secondary hover:bg-hover hover:text-btn-primary"
      >
        <UserRound size={16} strokeWidth={2.25} />
        <span className="max-w-[180px] truncate">{label}</span>
      </button>
      {open ? (
        <div role="menu" className="absolute right-0 mt-2 w-56 rounded-xl border border-border bg-card p-1 shadow-lg">
          <p className="truncate px-3 py-2 text-xs text-text-secondary">{user.email}</p>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false)
              setChanging(true)
            }}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-hover"
          >
            <KeyRound size={14} /> Change password
          </button>
          <button
            type="button"
            role="menuitem"
            disabled={logout.isPending}
            onClick={() => logout.mutate(undefined, { onSettled: () => navigate('/login', { replace: true }) })}
            className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-hover"
          >
            <LogOut size={14} /> Sign out
          </button>
        </div>
      ) : null}
      {changing ? <ChangePasswordDialog onClose={() => setChanging(false)} /> : null}
    </div>
  )
}

function ChangePasswordDialog({ onClose }: { onClose: () => void }) {
  const change = useChangePassword()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [nextError, setNextError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const problem = validateNewPassword(next)
    setNextError(problem)
    if (problem || !current) return
    change.mutate({ current_password: current, new_password: next }, { onSuccess: () => setDone(true) })
  }

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/40 px-4">
      <div role="dialog" aria-modal="true" aria-labelledby="chpw-title" className="w-full max-w-sm rounded-2xl bg-card p-6 text-text-primary shadow-xl">
        <h2 id="chpw-title" className="mb-4 text-xl font-extrabold">
          Change password
        </h2>
        {done ? (
          <>
            <p role="status" className="mb-4 text-sm text-success">
              Password updated.
            </p>
            <button type="button" onClick={onClose} className={submitButtonClass}>
              Close
            </button>
          </>
        ) : (
          <form onSubmit={handleSubmit} noValidate>
            <TextField id="current_password" label="Current password" type="password" value={current} onChange={setCurrent} autoComplete="current-password" autoFocus />
            <TextField id="new_password" label="New password" type="password" value={next} onChange={setNext} autoComplete="new-password" error={nextError} hint="At least 10 characters." />
            <FormError message={change.error ? authErrorMessage(change.error) : null} />
            <div className="mt-2 flex gap-2">
              <button type="button" onClick={onClose} className="flex-1 rounded-full border border-border px-4 py-2 text-sm font-semibold hover:bg-hover">
                Cancel
              </button>
              <button type="submit" disabled={change.isPending} className={`${submitButtonClass} flex-1`}>
                {change.isPending ? 'Saving…' : 'Update'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
