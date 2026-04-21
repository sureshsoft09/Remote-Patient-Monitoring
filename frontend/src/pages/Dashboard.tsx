import { useState, useCallback } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { rpmApi } from '../services/api'
import { useWebSocket, type PushNotification } from '../hooks/useWebSocket'
import { PatientCard } from '../components/PatientCard'
import { SeverityBadge } from '../components/SeverityBadge'
import { NotificationToast } from '../components/NotificationToast'
import clsx from 'clsx'

type SeverityFilter = 'All' | 'Critical' | 'Urgent' | 'Watch' | 'Informational'

function StatCard({ label, value, color }: { label: string; value: number | string; color?: string }) {
  return (
    <div className="bg-slate-900 rounded-xl p-5 flex flex-col gap-1">
      <span className="text-xs text-slate-400 uppercase tracking-wider">{label}</span>
      <span className={clsx('text-3xl font-bold', color ?? 'text-white')}>{value}</span>
    </div>
  )
}

export function Dashboard() {
  const queryClient = useQueryClient()
  const [filter, setFilter] = useState<SeverityFilter>('All')
  const [notifications, setNotifications] = useState<PushNotification[]>([])
  const [wsConnected, setWsConnected] = useState(false)

  const { data: stats } = useQuery({
    queryKey: ['dashboard-stats'],
    queryFn: rpmApi.getDashboardStats,
    refetchInterval: 15000,
  })

  const { data: patients = [], isLoading } = useQuery({
    queryKey: ['patients'],
    queryFn: rpmApi.getPatients,
    refetchInterval: 15000,
  })

  const onMessage = useCallback((notification: PushNotification) => {
    setNotifications(prev => [...prev, notification])
    // Invalidate queries to refresh patient list and stats
    queryClient.invalidateQueries({ queryKey: ['patients'] })
    queryClient.invalidateQueries({ queryKey: ['dashboard-stats'] })
  }, [queryClient])

  useWebSocket({
    onMessage,
    onConnect: () => setWsConnected(true),
    onDisconnect: () => setWsConnected(false),
  })

  const handleAcknowledge = async (alertId: string, patientId: string) => {
    await rpmApi.acknowledgeAlert(alertId, patientId, 'care-team')
    queryClient.invalidateQueries({ queryKey: ['alerts'] })
  }

  const filtered = filter === 'All'
    ? patients
    : patients.filter(p => p.alert_severity === filter)

  const sorted = [...filtered].sort((a, b) => b.risk_score - a.risk_score)

  const FILTERS: SeverityFilter[] = ['All', 'Critical', 'Urgent', 'Watch', 'Informational']

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="bg-slate-900 border-b border-slate-800 px-6 py-4">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-white">RPM Care Dashboard</h1>
            <p className="text-xs text-slate-400">AI-Powered Remote Patient Monitoring</p>
          </div>
          <div className="flex items-center gap-3">
            <span className={clsx(
              'flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full',
              wsConnected
                ? 'bg-emerald-900 text-emerald-300'
                : 'bg-slate-800 text-slate-400'
            )}>
              <span className={clsx('h-1.5 w-1.5 rounded-full', wsConnected ? 'bg-emerald-400 animate-pulse' : 'bg-slate-500')} />
              {wsConnected ? 'Live' : 'Reconnecting...'}
            </span>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-6 space-y-6">
        {/* Stats row */}
        {stats && (
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
            <StatCard label="Total Patients" value={stats.total_patients} />
            <StatCard label="Critical" value={stats.critical_count} color="text-red-400" />
            <StatCard label="Urgent" value={stats.urgent_count} color="text-orange-400" />
            <StatCard label="Watch" value={stats.watch_count} color="text-yellow-400" />
            <StatCard label="Informational" value={stats.informational_count} color="text-blue-400" />
            <StatCard label="Avg Risk Score" value={stats.avg_risk_score} color="text-slate-200" />
            <StatCard label="Alerts / Hour" value={stats.alerts_last_hour} color="text-purple-400" />
          </div>
        )}

        {/* Filter tabs */}
        <div className="flex gap-2 flex-wrap">
          {FILTERS.map(f => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={clsx(
                'px-3 py-1.5 rounded-lg text-sm font-medium transition',
                filter === f
                  ? 'bg-slate-700 text-white'
                  : 'text-slate-400 hover:text-white hover:bg-slate-800'
              )}
            >
              {f}
              {f !== 'All' && stats && (
                <span className="ml-1.5 text-xs opacity-70">
                  {f === 'Critical' ? stats.critical_count :
                   f === 'Urgent' ? stats.urgent_count :
                   f === 'Watch' ? stats.watch_count : stats.informational_count}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* Patient list */}
        {isLoading ? (
          <div className="text-slate-400 text-center py-12">Loading patients...</div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {sorted.map(patient => (
              <PatientCard key={patient.patient_id} patient={patient} />
            ))}
            {sorted.length === 0 && (
              <div className="col-span-3 text-center text-slate-500 py-12">
                No patients match this filter.
              </div>
            )}
          </div>
        )}
      </main>

      {/* Push notification toasts */}
      <NotificationToast notifications={notifications} onAcknowledge={handleAcknowledge} />
    </div>
  )
}
