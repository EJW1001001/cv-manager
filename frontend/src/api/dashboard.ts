/**
 * Dashboard data (`/api/dashboard/overview`): KPIs, trends, top opportunities, pipeline.
 *
 * @packageDocumentation
 */
import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { DashboardOverview } from '../types/dashboard'

/** Fetch the dashboard overview; all aggregates are computed server-side. */
export function fetchDashboardOverview() {
  return apiFetch<DashboardOverview>('/dashboard/overview')
}

/** Query hook for the dashboard overview. */
export function useDashboardOverview() {
  return useQuery({
    queryKey: ['dashboard-overview'],
    queryFn: fetchDashboardOverview,
  })
}
