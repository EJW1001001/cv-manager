// Web palette — lighter, airier than the desktop app's for a more modern feel.
export const colors = {
  bgMain: '#F1F5F9',
  sidebar: '#FFFFFF',
  card: '#FFFFFF',
  hover: '#EFF6FF',
  border: '#E2E8F0',
  textPrimary: '#0F172A',
  textSecondary: '#64748B',
  btnPrimary: '#2563EB',
  btnHover: '#1D4ED8',
  success: '#15803D',
  warning: '#B45309',
  error: '#DC2626',
  info: '#7C3AED',
} as const

export const chartPalette = [
  colors.btnPrimary,
  colors.info,
  colors.success,
  colors.error,
  colors.warning,
  '#0EA5E9',
  '#14B8A6',
  '#EC4899',
]

export const statusColors: Record<string, string> = {
  'In Progress': colors.btnPrimary,
  Interview: colors.info,
  Accepted: colors.success,
  Rejected: colors.error,
  Pending: colors.warning,
  Unknown: colors.textSecondary,
}

export function scoreColor(score: number): string {
  if (score >= 75) return colors.success
  if (score >= 50) return colors.warning
  return colors.error
}
