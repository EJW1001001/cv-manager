import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'

import { chartPalette, statusColors } from '../../theme/tokens'
import type { StatusCount } from '../../types/dashboard'

function SingleStatusCircle({ entry }: { entry: StatusCount }) {
  const color = statusColors[entry.status] ?? chartPalette[0]
  return (
    <div className="flex h-[280px] flex-col items-center justify-center gap-3">
      <div
        className="flex h-40 w-40 items-center justify-center rounded-full text-lg font-bold text-card"
        style={{ backgroundColor: color }}
      >
        100%
      </div>
      <div className="flex items-center gap-2 text-sm text-text-primary">
        <span className="inline-block h-3 w-3 rounded-sm" style={{ backgroundColor: color }} />
        {entry.status} ({entry.count})
      </div>
    </div>
  )
}

export default function StatusPieChart({ data }: { data: StatusCount[] }) {
  const isSingleCategory = data.length === 1

  return (
    <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
      <h3 className="mb-2 font-bold text-text-primary">Application Status</h3>
      {isSingleCategory ? (
        <SingleStatusCircle entry={data[0]} />
      ) : (
        <ResponsiveContainer width="100%" height={280}>
          <PieChart>
            <Pie
              data={data}
              dataKey="count"
              nameKey="status"
              cx="50%"
              cy="50%"
              outerRadius={90}
              paddingAngle={2}
              label={(entry) => `${entry.name} (${Math.round((entry.percent ?? 0) * 100)}%)`}
            >
              {data.map((entry, index) => (
                <Cell
                  key={entry.status}
                  fill={statusColors[entry.status] ?? chartPalette[index % chartPalette.length]}
                />
              ))}
            </Pie>
            <Tooltip />
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
