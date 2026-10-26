import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowDownAZ, ArrowUpAZ, ChevronRight } from 'lucide-react'

import type { PipelineRow } from '../../types/dashboard'
import { scoreColor } from '../../theme/tokens'
import { avatarColor, initials } from '../../utils/avatar'

type SortKey = 'company' | 'ats_score' | 'keyword_match' | 'interest_level'

const SORT_OPTIONS: { key: SortKey; label: string }[] = [
  { key: 'ats_score', label: 'ATS' },
  { key: 'company', label: 'Company' },
  { key: 'keyword_match', label: 'Keyword' },
  { key: 'interest_level', label: 'Interest' },
]

export default function PipelineTable({ rows }: { rows: PipelineRow[] }) {
  const navigate = useNavigate()
  const [sortKey, setSortKey] = useState<SortKey>('ats_score')
  const [sortDesc, setSortDesc] = useState(true)

  const sorted = useMemo(() => {
    const copy = [...rows]
    copy.sort((a, b) => {
      const left = a[sortKey]
      const right = b[sortKey]
      const cmp = typeof left === 'string' ? left.localeCompare(right as string) : (left as number) - (right as number)
      return sortDesc ? -cmp : cmp
    })
    return copy
  }, [rows, sortKey, sortDesc])

  if (rows.length === 0) {
    return (
      <div className="rounded-2xl border border-border bg-card p-8 text-center text-sm text-text-secondary shadow-sm">
        No applications in the pipeline yet.
      </div>
    )
  }

  return (
    <div className="rounded-2xl border border-border bg-card shadow-sm">
      <div className="flex items-center gap-1.5 border-b border-border p-3">
        {SORT_OPTIONS.map((option) => (
          <button
            key={option.key}
            type="button"
            onClick={() => (sortKey === option.key ? setSortDesc((d) => !d) : (setSortKey(option.key), setSortDesc(true)))}
            className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
              sortKey === option.key ? 'bg-hover text-btn-primary' : 'text-text-secondary hover:bg-bg-main'
            }`}
          >
            {option.label}
          </button>
        ))}
        <div className="flex-1" />
        <button
          type="button"
          onClick={() => setSortDesc((d) => !d)}
          className="rounded-full p-1.5 text-text-secondary hover:bg-bg-main hover:text-text-primary"
          title={sortDesc ? 'Descending' : 'Ascending'}
        >
          {sortDesc ? <ArrowDownAZ size={15} /> : <ArrowUpAZ size={15} />}
        </button>
      </div>

      <div className="flex flex-col gap-1 p-2">
        {sorted.map((row) => (
          <button
            key={row.id}
            type="button"
            onClick={() => navigate(`/applications?id=${row.id}`)}
            className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors hover:bg-bg-main"
          >
            <div
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
              style={{ backgroundColor: avatarColor(row.company || '?') }}
            >
              {initials(row.company)}
            </div>
            <div className="min-w-0 flex-1 truncate text-sm font-semibold text-text-primary">
              {row.company || 'Untitled'}
            </div>
            <div className="hidden shrink-0 items-center gap-4 text-xs sm:flex">
              <div className="text-center">
                <div className="text-text-secondary">ATS</div>
                <div className="font-bold" style={{ color: scoreColor(row.ats_score) }}>
                  {row.ats_score}
                </div>
              </div>
              <div className="text-center">
                <div className="text-text-secondary">Keyword</div>
                <div className="font-bold text-text-primary">{row.keyword_match}%</div>
              </div>
              <div className="text-center">
                <div className="text-text-secondary">Interest</div>
                <div className="font-bold text-text-primary">{row.interest_level}/10</div>
              </div>
            </div>
            <ChevronRight size={16} className="shrink-0 text-text-secondary" />
          </button>
        ))}
      </div>
    </div>
  )
}
