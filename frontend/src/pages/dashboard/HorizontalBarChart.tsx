import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { chartPalette } from '../../theme/tokens'
import type { Opportunity } from '../../types/dashboard'

interface HorizontalBarChartProps {
  title: string
  data: Opportunity[]
  valueKey: 'ats_score' | 'keyword_match'
  xLabel: string
}

export default function HorizontalBarChart({ title, data, valueKey, xLabel }: HorizontalBarChartProps) {
  return (
    <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
      <h3 className="mb-2 font-bold text-text-primary">{title}</h3>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} layout="vertical" margin={{ left: 16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E5DED5" horizontal={false} />
          <XAxis type="number" domain={[0, 100]} label={{ value: xLabel, position: 'insideBottom', offset: -4, fontSize: 11 }} tick={{ fontSize: 12 }} />
          <YAxis type="category" dataKey="company" width={100} tick={{ fontSize: 12 }} />
          <Tooltip />
          <Bar dataKey={valueKey} radius={[0, 4, 4, 0]}>
            {data.map((_, index) => (
              <Cell key={index} fill={chartPalette[index % chartPalette.length]} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
