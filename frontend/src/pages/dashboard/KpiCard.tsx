interface KpiCardProps {
  title: string
  value: string
  accent: string
  icon: React.ElementType
}

export default function KpiCard({ title, value, accent, icon: Icon }: KpiCardProps) {
  return (
    <div className="flex items-center gap-4 rounded-2xl border border-border bg-card p-4 shadow-sm">
      <div
        className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full"
        style={{ backgroundColor: `${accent}1A` }}
      >
        <Icon size={20} style={{ color: accent }} strokeWidth={2.5} />
      </div>
      <div className="min-w-0">
        <div className="truncate text-xs font-bold uppercase tracking-wide text-text-secondary">{title}</div>
        <div className="text-2xl font-extrabold" style={{ color: accent }}>
          {value}
        </div>
      </div>
    </div>
  )
}
