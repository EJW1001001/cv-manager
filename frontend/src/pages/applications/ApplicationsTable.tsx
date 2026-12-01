import { useMemo, useState } from 'react'
import { ArrowDownAZ, ArrowUpAZ, CalendarDays, ChevronDown, Loader2, Search, Trash2 } from 'lucide-react'

import type { Application } from '../../types/application'
import { useDeleteApplication } from '../../api/applications'
import { statusColors, scoreColor } from '../../theme/tokens'
import { avatarColor, initials } from '../../utils/avatar'
import ApplicationEditor from './ApplicationEditor'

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
  expandedIds: Set<number>
  onToggle: (id: number) => void
  onDeleted: (id: number) => void
}

export default function ApplicationsTable({
  applications,
  search,
  onSearchChange,
  expandedIds,
  onToggle,
  onDeleted,
}: ApplicationsTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>('date_sent')
  const [sortDesc, setSortDesc] = useState(true)
  const deleteMutation = useDeleteApplication()

  function handleDelete(app: Application) {
    if (!window.confirm(`Delete the application for ${app.company || 'this job'}? This cannot be undone.`)) return
    deleteMutation.mutate(app.id, { onSuccess: () => onDeleted(app.id) })
  }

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

  const active = useMemo(() => sorted.filter((app) => app.status !== 'Rejected'), [sorted])
  const rejected = useMemo(() => sorted.filter((app) => app.status === 'Rejected'), [sorted])

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-card p-3 shadow-sm">
        <div className="relative min-w-[220px] flex-1">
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

      {sorted.length === 0 ? (
        <div className="rounded-2xl border border-border bg-card px-3 py-10 text-center text-sm text-text-secondary shadow-sm">
          No applications found.
        </div>
      ) : (
        <>
          {active.map(renderCard)}
          {rejected.length > 0 ? (
            <>
              <div className="mt-4 flex items-center gap-3 text-xs font-bold uppercase tracking-wide text-text-secondary">
                <span>Rejected ({rejected.length})</span>
                <div className="h-px flex-1 bg-border" />
              </div>
              {rejected.map(renderCard)}
            </>
          ) : null}
        </>
      )}
    </div>
  )

  function renderCard(app: Application) {
    const open = expandedIds.has(app.id)
    return (
      <div
        key={app.id}
        id={`application-${app.id}`}
        className={`overflow-hidden rounded-2xl border bg-card shadow-sm transition-colors ${
          open ? 'border-btn-primary/40' : 'border-border'
        }`}
      >
        <div className="flex items-center gap-4 px-5 py-4">
          <div
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-sm font-bold text-white"
            style={{ backgroundColor: avatarColor(app.company || app.job || '?') }}
          >
            {initials(app.company || app.job)}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-base font-bold text-text-primary">{app.company || 'Untitled'}</div>
            <div className="truncate text-sm text-text-secondary">{app.job || 'No title'}</div>
          </div>
          {app.date_sent ? (
            <div className="hidden shrink-0 items-center gap-1.5 text-xs text-text-secondary sm:flex">
              <CalendarDays size={13} />
              {app.date_sent}
            </div>
          ) : null}
          <span
            className="shrink-0 rounded-full px-2.5 py-1 text-[11px] font-bold text-white"
            style={{ backgroundColor: statusColors[app.status] ?? statusColors.Unknown }}
          >
            {app.status}
          </span>
          <span
            className="w-14 shrink-0 text-right text-sm font-bold"
            style={{ color: scoreColor(app.ats_score ?? 0) }}
          >
            ATS {app.ats_score ?? '—'}
          </span>
          <button
            type="button"
            onClick={() => handleDelete(app)}
            disabled={deleteMutation.isPending && deleteMutation.variables === app.id}
            title="Delete application"
            className="shrink-0 rounded-full p-2 text-text-secondary transition-colors hover:bg-error/10 hover:text-error disabled:opacity-50"
          >
            {deleteMutation.isPending && deleteMutation.variables === app.id ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Trash2 size={16} />
            )}
          </button>
        </div>

        <button
          type="button"
          onClick={() => onToggle(app.id)}
          aria-expanded={open}
          className="flex w-full items-center justify-center gap-1.5 border-t border-border py-2 text-xs font-bold text-text-secondary transition-colors hover:bg-bg-main hover:text-btn-primary"
        >
          {open ? 'Hide description' : 'Show description'}
          <ChevronDown size={14} className={`transition-transform ${open ? 'rotate-180' : ''}`} />
        </button>

        {open ? (
          <div className="border-t border-border">
            <ApplicationEditor application={app} onDeleted={() => onDeleted(app.id)} />
          </div>
        ) : null}
      </div>
    )
  }
}
