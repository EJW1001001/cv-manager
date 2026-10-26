import { useEffect, useState } from 'react'

const PREFIX = 'cv-manager.'

function read<T>(key: string, initial: T): T {
  try {
    const raw = window.localStorage.getItem(PREFIX + key)
    return raw === null ? initial : (JSON.parse(raw) as T)
  } catch {
    return initial
  }
}

/**
 * `useState` that survives route changes and page reloads by mirroring the value to
 * `localStorage` (keys are prefixed with `cv-manager.`).
 *
 * Used so a running resume generation and its draft are not lost when the user switches
 * sections. If storage is unavailable it silently degrades to plain in-memory state.
 *
 * @param key - Storage key (without prefix); must be unique per piece of state.
 * @param initial - Value used when nothing (or invalid JSON) is stored.
 * @returns A `[value, setValue]` tuple, like `useState`.
 */
export function usePersistentState<T>(key: string, initial: T) {
  const [value, setValue] = useState<T>(() => read(key, initial))

  useEffect(() => {
    try {
      window.localStorage.setItem(PREFIX + key, JSON.stringify(value))
    } catch {
      // Storage unavailable (private mode, quota): keep working in memory only.
    }
  }, [key, value])

  return [value, setValue] as const
}
