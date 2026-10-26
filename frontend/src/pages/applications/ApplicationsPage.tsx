import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useApplications } from '../../api/applications'
import ApplicationsTable from './ApplicationsTable'

export default function ApplicationsPage() {
  const { data: applications, isLoading, isError, error } = useApplications()
  const [searchParams, setSearchParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const [expandedIds, setExpandedIds] = useState<Set<number>>(() => new Set())
  const appliedDeepLink = useRef(false)

  useEffect(() => {
    if (!applications || applications.length === 0 || appliedDeepLink.current) return
    appliedDeepLink.current = true

    const requestedId = Number(searchParams.get('id'))
    if (requestedId && applications.some((app) => app.id === requestedId)) {
      setExpandedIds(new Set([requestedId]))
      setSearchParams({}, { replace: true })
      window.requestAnimationFrame(() =>
        document.getElementById(`application-${requestedId}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
    }
  }, [applications, searchParams, setSearchParams])

  function toggle(id: number) {
    setExpandedIds((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  function handleDeleted(id: number) {
    setExpandedIds((current) => {
      const next = new Set(current)
      next.delete(id)
      return next
    })
  }

  if (isLoading) {
    return <div className="text-text-secondary">Loading applications…</div>
  }

  if (isError) {
    return <div className="text-error">Failed to load applications: {(error as Error).message}</div>
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-extrabold">Applications</h1>
        <p className="text-sm text-text-secondary">{applications?.length ?? 0} tracked applications</p>
      </div>

      <ApplicationsTable
        applications={applications ?? []}
        search={search}
        onSearchChange={setSearch}
        expandedIds={expandedIds}
        onToggle={toggle}
        onDeleted={handleDeleted}
      />
    </div>
  )
}
