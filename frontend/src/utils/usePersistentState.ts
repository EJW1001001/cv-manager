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

// useState that survives route changes and page reloads by mirroring the value to localStorage.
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
