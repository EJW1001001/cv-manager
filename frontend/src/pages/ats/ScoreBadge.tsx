import { Gauge } from 'lucide-react'

import { colors, scoreColor } from '../../theme/tokens'

export default function ScoreBadge({ score }: { score: number | null | undefined }) {
  const color = score == null ? colors.textSecondary : scoreColor(score)
  return (
    <div
      className="flex items-center gap-4 rounded-2xl border border-border bg-card px-5 py-4 shadow-sm"
      style={{ borderLeft: `4px solid ${color}` }}
    >
      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full" style={{ backgroundColor: `${color}1A` }}>
        <Gauge size={20} style={{ color }} strokeWidth={2.5} />
      </div>
      <div>
        <div className="text-xs font-bold uppercase tracking-wide text-text-secondary">ATS Score</div>
        <div className="text-2xl font-extrabold" style={{ color }}>
          {score == null ? '—' : `${score}/100`}
        </div>
      </div>
    </div>
  )
}
