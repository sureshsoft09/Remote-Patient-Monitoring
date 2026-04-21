import { useEffect, useRef, useCallback, useState } from 'react'

export interface PushNotification {
  type: 'alert' | 'vitals_update'
  alert_id?: string
  patient_id: string
  patient_name?: string
  severity?: 'Critical' | 'Urgent' | 'Watch' | 'Informational'
  risk_score?: number
  clinical_rationale?: string
  recommended_actions?: string[]
  timestamp: string
}

interface UseWebSocketOptions {
  onMessage: (notification: PushNotification) => void
  onConnect?: () => void
  onDisconnect?: () => void
}

export function useWebSocket({ onMessage, onConnect, onDisconnect }: UseWebSocketOptions) {
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [connected, setConnected] = useState(false)

  const connect = useCallback(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const url = `${protocol}://${window.location.host}/ws/notifications`

    const ws = new WebSocket(url)
    wsRef.current = ws

    ws.onopen = () => {
      setConnected(true)
      onConnect?.()
      // Send periodic pings to keep connection alive
      const pingInterval = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) ws.send('ping')
      }, 30000)
      ws.addEventListener('close', () => clearInterval(pingInterval))
    }

    ws.onmessage = (event) => {
      try {
        const data: PushNotification = JSON.parse(event.data)
        onMessage(data)
      } catch {
        // ignore non-JSON pong messages
      }
    }

    ws.onclose = () => {
      setConnected(false)
      onDisconnect?.()
      // Auto-reconnect after 3 seconds
      reconnectTimer.current = setTimeout(connect, 3000)
    }

    ws.onerror = () => {
      ws.close()
    }
  }, [onMessage, onConnect, onDisconnect])

  useEffect(() => {
    connect()
    return () => {
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current)
      wsRef.current?.close()
    }
  }, [connect])

  return { connected }
}
