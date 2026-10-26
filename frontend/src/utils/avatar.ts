import { chartPalette } from '../theme/tokens'

/** Up to two uppercase initials for an avatar badge (`'?'` for an empty name). */
export function initials(name: string): string {
  const trimmed = name.trim()
  if (!trimmed) return '?'
  const parts = trimmed.split(/\s+/)
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase()
}

/** Deterministic palette colour for a name, so a company keeps the same colour everywhere. */
export function avatarColor(name: string): string {
  let hash = 0
  for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) >>> 0
  return chartPalette[hash % chartPalette.length]
}
