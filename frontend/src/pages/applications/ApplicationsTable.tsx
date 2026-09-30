import { useMemo, useState } from 'react'
import { ArrowDownAZ, ArrowUpAZ, Search } from 'lucide-react'

import type { Application } from '../../types/application'
import { statusColors, scoreColor } from '../../theme/tokens'
import { avatarColor, initials } from '../../utils/avatar'

type SortKey = 'company' | 'status' | 'date_sent' | 'ats_score'

const SORT_OPTIONS: { key: SortKey; label: string }[] = [
  { key: 'date_sent', label: 'Date' },
  { key: 'company', label: 'Company' },
  { key: 'ats_score', label: 'ATS' },
]

interface ApplicationsTableProps {
  applications: Application[]
  search: string
  onSearchChange: (value: string) => void
  selectedId: number | null
  onSelect: (id: number) => void
}

export default function ApplicationsTable({
  applications,
  search,
  onSearchChange,
  selectedId,
  onSelect,
}: ApplicationsTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('date_sent')
  const [sortDesc, setSortDesc] = useState(true)

  const filtered = useMemo(() => {
    const text = search.toLowerCase().trim()
    if (!text) return applications
    return applications.filter(
      (app) => app.company.toLowerCase().includes(text) || app.job.toLowerCase().includes(text),
    )
  }, [applications, search])

  const sorted = useMemo(() => {
    const copy = [...filtered]
    copy.sort((a, b) => {
      const left = a[sortKey] ?? ''
      const right = b[sortKey] ?? ''
      const cmp =
        typeof left === 'string'
          ? left.localeCompare(right as string)
          : (left as number) - (right as number)
      return sortDesc ? -cmp : cmp
    })
    return copy
  }, [filtered, sortKey, sortDesc])

  return (
    <div className="flex h-full flex-col rounded-2xl border border-border bg-card shadow-sm">
      <div className="flex flex-col gap-3 border-b border-border p-4">
        <div className="relative">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-text-secondary" />
          <input
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
            placeholder="Search company or job..."
            className="w-full rounded-xl border border-border bg-bg-main py-2.5 pl-9 pr-3 text-sm outline-none transition-colors focus:border-btn-primary focus:bg-card"
          />
        </div>

        <div className="flex items-center gap-1.5">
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
      </div>

      <div className="flex-1 overflow-y-auto p-2">
        {sorted.length === 0 ? (
          <div className="px-3 py-10 text-center text-sm text-text-secondary">No applications found.</div>
        ) : (
          <div className="flex flex-col gap-1">
            {sorted.map((app) => (
              <button
                key={app.id}
                type="button"
                onClick={() => onSelect(app.id)}
                className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors ${
                  selectedId === app.id ? 'bg-hover ring-1 ring-btn-primary/30' : 'hover:bg-bg-main'
                }`}
              >
                <div
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white"
                  style={{ backgroundColor: avatarColor(app.company || app.job || '?') }}
                >
                  {initials(app.company || app.job)}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-semibold text-text-primary">{app.company || 'Untitled'}</div>
                  <div className="truncate text-xs text-text-secondary">{app.job || 'No title'}</div>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <span
                    className="rounded-full px-2 py-0.5 text-[10px] font-bold text-white"
                    style={{ backgroundColor: statusColors[app.status] ?? statusColors.Unknown }}
                  >
                    {app.status}
                  </span>
                  <span className="text-[11px] font-bold" style={{ color: scoreColor(app.ats_score ?? 0) }}>
                    ATS {app.ats_score ?? '—'}
                  </span>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
