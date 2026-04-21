import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  headers: { 'Content-Type': 'application/json' },
})

export interface VitalsReading {
  patient_id: string
  timestamp: string
  heart_rate: number | null
  systolic_bp: number | null
  diastolic_bp: number | null
  spo2: number | null
  temperature: number | null
  glucose: number | null
  respiratory_rate: number | null
  activity_level: number | null
  deterioration_factor?: number | null
}

export interface PatientSummary {
  patient_id: string
  name: string
  age: number
  gender: string
  conditions: string[]
  risk_score: number
  alert_severity: 'Critical' | 'Urgent' | 'Watch' | 'Informational'
  current_vitals: VitalsReading | null
  last_updated: string | null
}

export interface Alert {
  id: string
  patient_id: string
  patient_name: string
  severity: 'Critical' | 'Urgent' | 'Watch' | 'Informational'
  scenario_detected: string
  risk_score: number
  clinical_rationale: string
  recommended_actions: string[]
  vital_trend_summary: string
  multi_signal_summary: string
  predictive_summary: string
  acknowledged: boolean
  acknowledged_by: string | null
  created_at: string
  updated_at: string | null
}

export interface DashboardStats {
  total_patients: number
  critical_count: number
  urgent_count: number
  watch_count: number
  informational_count: number
  avg_risk_score: number
  alerts_last_hour: number
}

export interface AgentLog {
  id: string
  patient_id: string
  run_timestamp: string
  vital_trend_output: Record<string, unknown>
  multi_signal_output: Record<string, unknown>
  predictive_risk_output: Record<string, unknown>
  triage_output: Record<string, unknown>
  total_duration_ms: number | null
}

export const rpmApi = {
  getDashboardStats: () => api.get<DashboardStats>('/dashboard/stats').then(r => r.data),
  getPatients: () => api.get<PatientSummary[]>('/patients').then(r => r.data),
  getPatient: (id: string) => api.get(`/patients/${id}`).then(r => r.data),
  getPatientVitals: (id: string, limit = 48) =>
    api.get<VitalsReading[]>(`/patients/${id}/vitals?limit=${limit}`).then(r => r.data),
  getPatientAgentLog: (id: string) =>
    api.get<AgentLog>(`/patients/${id}/agent-log`).then(r => r.data),
  triggerAnalysis: (id: string) =>
    api.post(`/patients/${id}/trigger-analysis`).then(r => r.data),

  getAlerts: (params?: { severity?: string; acknowledged?: boolean; limit?: number }) =>
    api.get<Alert[]>('/alerts', { params }).then(r => r.data),
  getAlert: (alertId: string, patientId: string) =>
    api.get<Alert>(`/alerts/${alertId}?patient_id=${patientId}`).then(r => r.data),
  acknowledgeAlert: (alertId: string, patientId: string, acknowledgedBy: string) =>
    api.post<Alert>(`/alerts/${alertId}/acknowledge?patient_id=${patientId}`, {
      acknowledged_by: acknowledgedBy,
    }).then(r => r.data),
}
