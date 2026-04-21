import { useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { formatDistanceToNow } from 'date-fns'
import type { PatientSummary } from '../services/api'
import { SeverityBadge } from './SeverityBadge'

interface Props {
  patient: PatientSummary
}

function RiskGauge({ score }: { score: number }) {
  const color = score >= 75 ? '#ef4444' : score >= 50 ? '#f97316' : score >= 25 ? '#eab308' : '#22c55e'
  const pct = Math.min(100, score)
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-2 rounded-full bg-slate-700 overflow-hidden">
        <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, backgroundColor: color }} />
      </div>
      <span className="text-sm font-bold" style={{ color }}>{score.toFixed(0)}</span>
    </div>
  )
}

function VitalPill({ label, value, unit }: { label: string; value: number | null | undefined; unit: string }) {
  return (
    <div className="flex flex-col items-center bg-slate-800 rounded-lg px-2 py-1.5 min-w-[56px]">
      <span className="text-xs text-slate-400">{label}</span>
      <span className="text-sm font-semibold text-slate-100">
        {value != null ? value : '—'}
        <span className="text-xs text-slate-500 ml-0.5">{unit}</span>
      </span>
    </div>
  )
}

export function PatientCard({ patient }: Props) {
  const navigate = useNavigate()
  const v = patient.current_vitals

  const borderColor: Record<string, string> = {
    Critical: 'border-red-500',
    Urgent: 'border-orange-500',
    Watch: 'border-yellow-500',
    Informational: 'border-slate-700',
  }

  return (
    <div
      onClick={() => navigate(`/patients/${patient.patient_id}`)}
      className={clsx(
        'bg-slate-900 rounded-xl border-l-4 p-4 cursor-pointer hover:bg-slate-800 transition-colors',
        borderColor[patient.alert_severity]
      )}
    >
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <h3 className="font-semibold text-white text-base">{patient.name}</h3>
          <p className="text-xs text-slate-400 mt-0.5">
            {patient.age}y {patient.gender} · {patient.patient_id}
          </p>
          {patient.conditions.length > 0 && (
            <p className="text-xs text-slate-500 mt-0.5 truncate max-w-[180px]">
              {patient.conditions.join(', ')}
            </p>
          )}
        </div>
        <div className="flex flex-col items-end gap-1.5 shrink-0">
          <SeverityBadge severity={patient.alert_severity} size="sm" />
          <RiskGauge score={patient.risk_score} />
        </div>
      </div>

      {v && (
        <div className="flex gap-1.5 flex-wrap">
          <VitalPill label="HR" value={v.heart_rate} unit="bpm" />
          <VitalPill label="BP" value={v.systolic_bp != null ? v.systolic_bp : null} unit="sys" />
          <VitalPill label="SpO2" value={v.spo2} unit="%" />
          <VitalPill label="Temp" value={v.temperature} unit="°C" />
          <VitalPill label="Gluc" value={v.glucose} unit="mg" />
          <VitalPill label="RR" value={v.respiratory_rate} unit="/m" />
        </div>
      )}

      {patient.last_updated && (
        <p className="text-xs text-slate-600 mt-2">
          Updated {formatDistanceToNow(new Date(patient.last_updated), { addSuffix: true })}
        </p>
      )}
    </div>
  )
}
