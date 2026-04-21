import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer
} from 'recharts'
import { format } from 'date-fns'
import type { VitalsReading } from '../services/api'

interface Props {
  vitals: VitalsReading[]
  signals?: Array<keyof VitalsReading>
}

const SIGNAL_CONFIG: Record<string, { color: string; label: string; unit: string }> = {
  heart_rate: { color: '#ef4444', label: 'Heart Rate', unit: 'bpm' },
  systolic_bp: { color: '#3b82f6', label: 'Systolic BP', unit: 'mmHg' },
  spo2: { color: '#10b981', label: 'SpO2', unit: '%' },
  temperature: { color: '#f59e0b', label: 'Temperature', unit: '°C' },
  glucose: { color: '#8b5cf6', label: 'Glucose', unit: 'mg/dL' },
  respiratory_rate: { color: '#06b6d4', label: 'Resp. Rate', unit: '/min' },
}

const DEFAULT_SIGNALS: Array<keyof VitalsReading> = [
  'heart_rate', 'systolic_bp', 'spo2', 'respiratory_rate'
]

export function VitalsTrendChart({ vitals, signals = DEFAULT_SIGNALS }: Props) {
  const data = vitals.map(v => ({
    time: format(new Date(v.timestamp), 'HH:mm'),
    ...Object.fromEntries(signals.map(s => [s, v[s]])),
  }))

  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={data} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="time" tick={{ fontSize: 11, fill: '#94a3b8' }} />
        <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} />
        <Tooltip
          contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
          labelStyle={{ color: '#cbd5e1' }}
          itemStyle={{ color: '#e2e8f0' }}
        />
        <Legend wrapperStyle={{ fontSize: 12, color: '#94a3b8' }} />
        {signals.map(signal => {
          const cfg = SIGNAL_CONFIG[signal as string]
          if (!cfg) return null
          return (
            <Line
              key={signal as string}
              type="monotone"
              dataKey={signal as string}
              name={`${cfg.label} (${cfg.unit})`}
              stroke={cfg.color}
              strokeWidth={2}
              dot={false}
              connectNulls={false}
            />
          )
        })}
      </LineChart>
    </ResponsiveContainer>
  )
}
