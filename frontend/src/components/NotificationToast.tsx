import { useEffect, useState } from 'react'
import clsx from 'clsx'
import type { PushNotification } from '../hooks/useWebSocket'

interface ToastItem extends PushNotification {
  id: number
  dismissing: boolean
}

interface Props {
  notifications: PushNotification[]
  onAcknowledge?: (alertId: string, patientId: string) => void
}

export function NotificationToast({ notifications, onAcknowledge }: Props) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const [idCounter, setIdCounter] = useState(0)

  useEffect(() => {
    if (notifications.length === 0) return
    const latest = notifications[notifications.length - 1]
    if (latest.type !== 'alert') return

    const id = idCounter
    setIdCounter(c => c + 1)
    setToasts(prev => [...prev, { ...latest, id, dismissing: false }])

    // Auto-dismiss non-critical after 8s
    if (latest.severity !== 'Critical') {
      setTimeout(() => dismiss(id), 8000)
    }
  }, [notifications])

  const dismiss = (id: number) => {
    setToasts(prev => prev.map(t => t.id === id ? { ...t, dismissing: true } : t))
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 400)
  }

  const severityStyle: Record<string, string> = {
    Critical: 'border-red-500 bg-red-950',
    Urgent: 'border-orange-500 bg-orange-950',
    Watch: 'border-yellow-500 bg-yellow-950',
    Informational: 'border-blue-500 bg-blue-950',
  }

  const severityIcon: Record<string, string> = {
    Critical: '🚨',
    Urgent: '⚠️',
    Watch: '👁️',
    Informational: 'ℹ️',
  }

  return (
    <div className="fixed top-4 right-4 z-50 flex flex-col gap-3 max-w-sm">
      {toasts.map(toast => (
        <div
          key={toast.id}
          className={clsx(
            'rounded-xl border-l-4 p-4 shadow-2xl transition-all duration-400',
            severityStyle[toast.severity ?? 'Informational'],
            toast.dismissing ? 'opacity-0 translate-x-full' : 'opacity-100 translate-x-0'
          )}
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-2 flex-1 min-w-0">
              <span className="text-xl shrink-0">{severityIcon[toast.severity ?? 'Informational']}</span>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-white text-sm">{toast.severity} Alert</span>
                  <span className="text-xs text-slate-400">Risk: {toast.risk_score?.toFixed(0)}</span>
                </div>
                <p className="text-sm font-medium text-slate-200 truncate">{toast.patient_name}</p>
                <p className="text-xs text-slate-400 mt-1 line-clamp-2">{toast.clinical_rationale}</p>
                {toast.recommended_actions && toast.recommended_actions.length > 0 && (
                  <p className="text-xs text-slate-300 mt-1 font-medium">
                    → {toast.recommended_actions[0]}
                  </p>
                )}
              </div>
            </div>
            <button
              onClick={() => dismiss(toast.id)}
              className="text-slate-400 hover:text-white text-lg shrink-0 leading-none"
            >
              ×
            </button>
          </div>
          {toast.alert_id && onAcknowledge && (
            <div className="flex gap-2 mt-3">
              <button
                onClick={() => {
                  onAcknowledge(toast.alert_id!, toast.patient_id)
                  dismiss(toast.id)
                }}
                className="flex-1 text-xs bg-white/10 hover:bg-white/20 text-white rounded-lg py-1.5 px-3 transition"
              >
                Acknowledge
              </button>
              <button
                onClick={() => dismiss(toast.id)}
                className="text-xs bg-white/5 hover:bg-white/10 text-slate-300 rounded-lg py-1.5 px-3 transition"
              >
                Dismiss
              </button>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
