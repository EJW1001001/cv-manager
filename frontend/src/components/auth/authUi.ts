import { useEffect, useState } from 'react'

/**
 * Remaining whole seconds of a `Retry-After` wait; `0` when idle. The countdown restarts
 * whenever `resetKey` (the error object of the last attempt) changes.
 */
export function useCountdown(retryAfter: number | null, resetKey: unknown): number {
  const [state, setState] = useState({ key: resetKey, left: retryAfter ?? 0 })
  let current = state
  if (state.key !== resetKey) {
    current = { key: resetKey, left: retryAfter ?? 0 }
    setState(current)
  }

  useEffect(() => {
    if (current.left <= 0) return
    const timer = setTimeout(() => setState({ key: current.key, left: current.left - 1 }), 1000)
    return () => clearTimeout(timer)
  }, [current.key, current.left])

  return current.left
}

export const submitButtonClass =
  'w-full rounded-full bg-btn-primary px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-btn-hover disabled:cursor-not-allowed disabled:opacity-60'
