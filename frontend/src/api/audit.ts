import type { Page } from './catalog'
import { api } from './client'

export type ActorRole = 'owner' | 'manager' | 'worker' | 'member' | 'platform_admin' | ''

export interface AuditRow {
  id: number
  /** São Paulo time, as recorded (ISO with offset). */
  created_at: string
  /** null for automatic actions (scheduled jobs). */
  /** id is null for a platform admin shown to a library (their identity is not shared). */
  actor: { id: number | null; name: string; role: ActorRole } | null
  action: string
  action_label: string
  category: string
  /** Platform view only: the library the event is about. */
  library: string | null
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
  library: (libraryId: number, filters: AuditFilters) =>
    api<Page<AuditRow>>(`/libraries/${libraryId}/audit/${query(filters)}`),
  libraryOptions: (libraryId: number) =>
    api<{ categories: AuditCategory[] }>(`/libraries/${libraryId}/audit/options/`),
  platform: (filters: AuditFilters) => api<Page<AuditRow>>(`/platform/audit/${query(filters)}`),
  platformOptions: () => api<{ categories: AuditCategory[] }>('/platform/audit/options/'),
}
