import { Link } from 'react-router-dom'
import { Briefcase, Clock, Gauge, PlusCircle, Target } from 'lucide-react'

import { useDashboardOverview } from '../../api/dashboard'
import { colors } from '../../theme/tokens'
import KpiCard from './KpiCard'
import ApplicationsPerMonthChart from './ApplicationsPerMonthChart'
import StatusPieChart from './StatusPieChart'
import HorizontalBarChart from './HorizontalBarChart'
import PipelineTable from './PipelineTable'

function SectionHeader({ children }: { children: React.ReactNode }) {
  return <h2 className="mb-2 text-xs font-bold uppercase tracking-wide text-text-secondary">{children}</h2>
}

export default function DashboardPage() {
  const { data, isLoading, isError, error } = useDashboardOverview()

  if (isLoading) {
    return <p className="text-text-secondary">Loading dashboard…</p>
  }

  if (isError || !data) {
    return <p className="text-error">Failed to load dashboard: {(error as Error)?.message}</p>
  }

  if (data.kpis.total_applications === 0) {
    return (
      <div className="flex flex-col gap-5">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-border bg-card p-16 text-center shadow-sm">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-hover text-btn-primary">
            <Briefcase size={26} />
          </div>
          <div className="text-lg font-bold">No applications tracked yet</div>
          <p className="max-w-sm text-sm text-text-secondary">
            Once you add or generate applications, your KPIs, trends, and pipeline will show up here.
          </p>
          <Link
            to="/applications/new"
            className="mt-2 flex items-center gap-2 rounded-full bg-btn-primary px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-btn-hover"
          >
            <PlusCircle size={16} />
            Add your first application
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-2xl font-bold">Dashboard</h1>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard title="Total Applications" value={String(data.kpis.total_applications)} accent={colors.btnHover} icon={Briefcase} />
        <KpiCard title="Average ATS" value={String(data.kpis.avg_ats_score)} accent={colors.success} icon={Gauge} />
        <KpiCard title="Keyword Match" value={`${data.kpis.avg_keyword_match}%`} accent={colors.warning} icon={Target} />
        <KpiCard title="Avg Response" value={`${data.kpis.avg_response_days} Days`} accent={colors.info} icon={Clock} />
      </div>

      <div>
        <SectionHeader>Trends</SectionHeader>
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ApplicationsPerMonthChart data={data.trends.applications_per_month} />
          <StatusPieChart data={data.trends.status_breakdown} />
        </div>
      </div>

      <div>
        <SectionHeader>Top Opportunities</SectionHeader>
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <HorizontalBarChart
            title="Most Promising Applications"
            data={data.top_opportunities.by_ats}
            valueKey="ats_score"
            xLabel="ATS Score"
          />
          <HorizontalBarChart
            title="Keyword Match"
            data={data.top_opportunities.by_keyword_match}
            valueKey="keyword_match"
            xLabel="Keyword Match %"
          />
        </div>
      </div>

      <div>
        <SectionHeader>Pipeline Details</SectionHeader>
        <PipelineTable rows={data.pipeline} />
      </div>
    </div>
  )
}
