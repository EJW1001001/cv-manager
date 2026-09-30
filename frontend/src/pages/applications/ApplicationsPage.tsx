import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useApplications } from '../../api/applications'
import ApplicationsTable from './ApplicationsTable'
import ApplicationEditor from './ApplicationEditor'

export default function ApplicationsPage() {
  const { data: applications, isLoading, isError, error } = useApplications()
  const [searchParams, setSearchParams] = useSearchParams()
  const [search, setSearch] = useState('')
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const appliedDeepLink = useRef(false)

  useEffect(() => {
    if (!applications || applications.length === 0) return

    if (!appliedDeepLink.current) {
      appliedDeepLink.current = true
      const requestedId = Number(searchParams.get('id'))
      if (requestedId && applications.some((app) => app.id === requestedId)) {
        setSelectedId(requestedId)
        setSearchParams({}, { replace: true })
        return
      }
    }

    if (selectedId === null || !applications.some((app) => app.id === selectedId)) {
      setSelectedId(applications[0].id)
    }
  }, [applications, selectedId, searchParams, setSearchParams])

  if (isLoading) {
    return <div className="text-text-secondary">Loading applications…</div>
  }

  if (isError) {
    return <div className="text-error">Failed to load applications: {(error as Error).message}</div>
  }

  const selected = applications?.find((app) => app.id === selectedId) ?? null

  return (
    <div className="flex h-full flex-col gap-4">
      <div>
        <h1 className="text-2xl font-extrabold">Applications</h1>
        <p className="text-sm text-text-secondary">{applications?.length ?? 0} tracked applications</p>
      </div>

      <div className="grid flex-1 grid-cols-[380px_1fr] gap-4" style={{ minHeight: '70vh' }}>
        <ApplicationsTable
          applications={applications ?? []}
          search={search}
          onSearchChange={setSearch}
          selectedId={selectedId}
          onSelect={setSelectedId}
        />

        {selected ? (
          <ApplicationEditor application={selected} onDeleted={() => setSelectedId(null)} />
        ) : (
          <div className="flex items-center justify-center rounded-xl border border-border bg-card text-text-secondary">
            Select an application to view details.
          </div>
        )}
      </div>
    </div>
  )
}
