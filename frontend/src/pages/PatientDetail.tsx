import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { formatDistanceToNow, format } from 'date-fns'
import { rpmApi } from '../services/api'
import { SeverityBadge } from '../components/SeverityBadge'
import { VitalsTrendChart } from '../components/VitalsTrendChart'
import clsx from 'clsx'

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-slate-900 rounded-xl p-5">
      <h2 className="text-sm font-semibold text-slate-300 uppercase tracking-wider mb-4">{title}</h2>
      {children}
    </div>
  )
}

function AgentPanel({ title, data, color }: { title: string; data: Record<string, unknown>; color: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className={clsx('rounded-lg border-l-4 bg-slate-800 p-3', color)}>
      <button
        onClick={() => setOpen(o => !o)}
        className="flex items-center justify-between w-full text-left"
      >
        <span className="text-sm font-semibold text-slate-200">{title}</span>
        <span className="text-slate-400 text-lg">{open ? '−' : '+'}</span>
      </button>
      {open && (
        <pre className="text-xs text-slate-400 mt-3 overflow-auto max-h-64 whitespace-pre-wrap">
          {JSON.stringify(data, null, 2)}
        </pre>
      )}
    </div>
  )
}

export function PatientDetail() {
  const { patientId } = useParams<{ patientId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const { data: patient, isLoading: patientLoading } = useQuery({
    queryKey: ['patient', patientId],
    queryFn: () => rpmApi.getPatient(patientId!),
    refetchInterval: 30000,
    enabled: !!patientId,
  })

  const { data: vitals = [] } = useQuery({
    queryKey: ['vitals', patientId],
    queryFn: () => rpmApi.getPatientVitals(patientId!, 48),
    refetchInterval: 30000,
    enabled: !!patientId,
  })

  const { data: agentLog } = useQuery({
    queryKey: ['agent-log', patientId],
    queryFn: () => rpmApi.getPatientAgentLog(patientId!),
    enabled: !!patientId,
  })

  const { data: alerts = [] } = useQuery({
    queryKey: ['patient-alerts', patientId],
    queryFn: () => rpmApi.getAlerts({ limit: 10 }),
    enabled: !!patientId,
  })
  const patientAlerts = alerts.filter(a => a.patient_id === patientId)

  const triggerMutation = useMutation({
    mutationFn: () => rpmApi.triggerAnalysis(patientId!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['patient', patientId] })
      queryClient.invalidateQueries({ queryKey: ['agent-log', patientId] })
    },
  })

  const ackMutation = useMutation({
    mutationFn: ({ alertId }: { alertId: string }) =>
      rpmApi.acknowledgeAlert(alertId, patientId!, 'care-team'),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['patient-alerts', patientId] }),
  })

  if (patientLoading) return <div className="min-h-screen bg-slate-950 flex items-center justify-center text-slate-400">Loading...</div>
  if (!patient) return <div className="min-h-screen bg-slate-950 flex items-center justify-center text-red-400">Patient not found</div>

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="bg-slate-900 border-b border-slate-800 px-6 py-4">
        <div className="max-w-5xl mx-auto flex items-center gap-4">
          <button onClick={() => navigate('/')} className="text-slate-400 hover:text-white text-sm">
            ← Back
          </button>
          <div className="flex-1">
            <div className="flex items-center gap-3">
              <h1 className="text-xl font-bold text-white">{patient.name}</h1>
              <SeverityBadge severity={patient.alert_severity} />
            </div>
            <p className="text-xs text-slate-400">
              {patient.patient_id} · {patient.age}y {patient.gender} · {patient.conditions.join(', ') || 'No conditions'}
            </p>
          </div>
          <button
            onClick={() => triggerMutation.mutate()}
            disabled={triggerMutation.isPending}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition"
          >
            {triggerMutation.isPending ? 'Analysing...' : 'Run Analysis'}
          </button>
        </div>
      </header>

      <main className="max-w-5xl mx-auto px-6 py-6 space-y-5">
        {/* Risk score */}
        <div className="bg-slate-900 rounded-xl p-5 flex items-center justify-between">
          <div>
            <p className="text-xs text-slate-400 uppercase tracking-wider">Deterioration Risk Score</p>
            <p className={clsx('text-5xl font-bold mt-1',
              patient.risk_score >= 75 ? 'text-red-400' :
              patient.risk_score >= 50 ? 'text-orange-400' :
              patient.risk_score >= 25 ? 'text-yellow-400' : 'text-emerald-400'
            )}>
              {patient.risk_score.toFixed(0)}
              <span className="text-lg text-slate-500 font-normal">/100</span>
            </p>
          </div>
          {patient.last_updated && (
            <p className="text-xs text-slate-500">
              Last updated {formatDistanceToNow(new Date(patient.last_updated), { addSuffix: true })}
            </p>
          )}
        </div>

        {/* Vitals trend */}
        <Section title="Vital Signs Trend (Last 24h)">
          {vitals.length > 0
            ? <VitalsTrendChart vitals={vitals} />
            : <p className="text-slate-500 text-sm">No vitals data available</p>
          }
        </Section>

        {/* Current vitals */}
        {patient.current_vitals && (
          <Section title="Current Vitals">
            <div className="grid grid-cols-3 sm:grid-cols-6 gap-3">
              {[
                { label: 'Heart Rate', value: patient.current_vitals.heart_rate, unit: 'bpm' },
                { label: 'Systolic BP', value: patient.current_vitals.systolic_bp, unit: 'mmHg' },
                { label: 'SpO2', value: patient.current_vitals.spo2, unit: '%' },
                { label: 'Temperature', value: patient.current_vitals.temperature, unit: '°C' },
                { label: 'Glucose', value: patient.current_vitals.glucose, unit: 'mg/dL' },
                { label: 'Resp Rate', value: patient.current_vitals.respiratory_rate, unit: '/min' },
              ].map(({ label, value, unit }) => (
                <div key={label} className="bg-slate-800 rounded-lg p-3 text-center">
                  <p className="text-xs text-slate-400 mb-1">{label}</p>
                  <p className="text-lg font-bold text-white">
                    {value != null ? value : '—'}
                    <span className="text-xs text-slate-500 font-normal ml-1">{unit}</span>
                  </p>
                </div>
              ))}
            </div>
          </Section>
        )}

        {/* Agent reasoning */}
        {agentLog && (
          <Section title="Agent Reasoning">
            <div className="space-y-3">
              <AgentPanel
                title="Vital Trend Agent"
                data={agentLog.vital_trend_output as Record<string, unknown>}
                color="border-blue-500"
              />
              <AgentPanel
                title="Multi-Signal Correlation Agent"
                data={agentLog.multi_signal_output as Record<string, unknown>}
                color="border-purple-500"
              />
              <AgentPanel
                title="Predictive Risk Agent"
                data={agentLog.predictive_risk_output as Record<string, unknown>}
                color="border-orange-500"
              />
              <AgentPanel
                title="Alert Triage Agent"
                data={agentLog.triage_output as Record<string, unknown>}
                color="border-red-500"
              />
            </div>
            {agentLog.total_duration_ms && (
              <p className="text-xs text-slate-600 mt-3">
                Pipeline ran in {agentLog.total_duration_ms}ms ·{' '}
                {format(new Date(agentLog.run_timestamp), 'MMM d, HH:mm:ss')}
              </p>
            )}
          </Section>
        )}

        {/* Alert history */}
        {patientAlerts.length > 0 && (
          <Section title="Recent Alerts">
            <div className="space-y-3">
              {patientAlerts.map(alert => (
                <div key={alert.id} className="bg-slate-800 rounded-lg p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <SeverityBadge severity={alert.severity} size="sm" />
                        <span className="text-xs text-slate-400">
                          {formatDistanceToNow(new Date(alert.created_at), { addSuffix: true })}
                        </span>
                        {alert.acknowledged && (
                          <span className="text-xs text-emerald-400">✓ Acknowledged by {alert.acknowledged_by}</span>
                        )}
                      </div>
                      <p className="text-sm text-slate-300">{alert.clinical_rationale}</p>
                      {alert.recommended_actions.length > 0 && (
                        <ul className="mt-2 space-y-0.5">
                          {alert.recommended_actions.map((action, i) => (
                            <li key={i} className="text-xs text-slate-400">→ {action}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                    {!alert.acknowledged && (
                      <button
                        onClick={() => ackMutation.mutate({ alertId: alert.id })}
                        className="shrink-0 text-xs bg-slate-700 hover:bg-slate-600 text-white px-3 py-1.5 rounded-lg transition"
                      >
                        Acknowledge
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Section>
        )}
      </main>
    </div>
  )
}
