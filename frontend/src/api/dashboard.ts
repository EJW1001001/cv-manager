import { useQuery } from '@tanstack/react-query'

import { apiFetch } from './client'
import type { DashboardOverview } from '../types/dashboard'

export function fetchDashboardOverview() {
  return apiFetch<DashboardOverview>('/dashboard/overview')
}

export function useDashboardOverview() {
  return useQuery({
    queryKey: ['dashboard-overview'],
    queryFn: fetchDashboardOverview,
  })
}
