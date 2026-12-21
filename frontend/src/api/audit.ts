import type { Page } from './catalog'
import { api } from './client'

export type ActorRole = 'owner' | 'manager' | 'worker' | 'member' | ''

export interface AuditRow {
  id: number
  /** São Paulo time, as recorded (ISO with offset). */
  created_at: string
  /** null for automatic actions (scheduled jobs, command line). */
  actor: { id: number; name: string; role: ActorRole } | null
  action: string
  action_label: string
  category: string
  /** What the event is about ('' when that record no longer exists). */
  target: string
  summary: string
  details: { label: string; value: string }[]
  ip: string
  browser: string
}

export interface AuditCategory {
  value: string
  label: string
  actions: { value: string; label: string }[]
}

export interface AuditFilters {
  start: string
  end: string
  category: string
  action: string
  person: string
  page: number
}

function query(filters: AuditFilters): string {
  const params = new URLSearchParams()
  for (const key of ['start', 'end', 'category', 'action', 'person'] as const) {
    if (filters[key]) params.set(key, filters[key])
  }
  if (filters.page > 1) params.set('page', String(filters.page))
  const text = params.toString()
  return text ? `?${text}` : ''
}

export const auditApi = {
  library: (filters: AuditFilters) =>
    api<Page<AuditRow>>(`/library/audit/${query(filters)}`),
  libraryOptions: () =>
    api<{ categories: AuditCategory[] }>(`/library/audit/options/`),
}
