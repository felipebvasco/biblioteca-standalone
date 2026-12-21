import { api } from './client'
import type { LoanFilter } from './loans'

export type PeriodKey = '7d' | '30d' | 'month' | 'last_month' | 'year' | 'custom'

export interface PeriodChoice {
  period: PeriodKey
  /** ISO dates, only for a custom period. */
  start?: string
  end?: string
}

export interface TopItem {
  kind: 'book' | 'issue'
  id: number
  title: string
  issue?: string
  loans: number
}

export interface OverdueRow {
  loan_id: number
  member_id: number
  member_name: string
  card_number: string
  title: string
  issue: string
  registration_number: number
  due_date: string
  days_late: number
  fine_so_far: string
}

export interface Dashboard {
  period: {
    key: PeriodKey
    start: string
    end: string
    previous_start: string
    previous_end: string
    bucket: 'day' | 'week' | 'month'
  }
  generated_at: string
  summary: {
    active_loans: number
    overdue_loans: number
    pickups: number
    pickups_previous: number
    pickups_change: number | null
    fine_revenue: string
    fine_revenue_previous: string
    fine_revenue_change: number | null
    fines_outstanding: string
    fines_waived: string
    new_members: number
    new_members_previous: number
    new_members_change: number | null
  }
  fine_revenue_by_method: Record<string, string>
  series: {
    labels: string[]
    pickups: number[]
    pickups_previous: number[]
    fines_counter: string[]
    fines_online: string[]
    new_adults: number[]
    new_minors: number[]
  }
  top_items: { all: TopItem[]; books: TopItem[]; magazines: TopItem[] }
}

function periodParams(choice: PeriodChoice): URLSearchParams {
  const params = new URLSearchParams({ period: choice.period })
  if (choice.period === 'custom') {
    params.set('start', choice.start ?? '')
    params.set('end', choice.end ?? '')
  }
  return params
}

const lib = (libraryId: number) => `/libraries/${libraryId}`

export const reportsApi = {
  dashboard: (libraryId: number, choice: PeriodChoice) =>
    api<Dashboard>(`${lib(libraryId)}/dashboard/?${periodParams(choice)}`),
  /** Member names: loaded once per visit, and logged as a personal-data view. */
  overdue: (libraryId: number) => api<OverdueRow[]>(`${lib(libraryId)}/dashboard/overdue/`),
  /** Downloads go through a plain link (the session cookie authenticates it). */
  dashboardExportUrl: (libraryId: number, choice: PeriodChoice, kind: 'pdf' | 'xlsx') => {
    const params = periodParams(choice)
    params.set('kind', kind)
    return `/api${lib(libraryId)}/dashboard/export/?${params}`
  },
  loansExportUrl: (
    libraryId: number,
    filters: { status: LoanFilter; q: string },
    kind: 'csv' | 'pdf',
  ) => {
    const params = new URLSearchParams({ kind })
    if (filters.status !== 'all') params.set('status', filters.status)
    if (filters.q) params.set('q', filters.q)
    return `/api${lib(libraryId)}/loans/export/?${params}`
  },
}
