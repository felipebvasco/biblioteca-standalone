import { api } from './client'
import type { Loan } from './loans'

export type FineStatus = 'open' | 'pending' | 'paid' | 'waived'
export type FineReason = 'late' | 'damage' | 'lost'
export type CounterMethod = 'cash' | 'pix' | 'card'

export interface Fine {
  id: number
  status: FineStatus
  status_display: string
  reason: FineReason
  reason_display: string
  library: { id: number; name: string }
  item: Loan['item']
  registration_number: number
  due_date: string | null
  /** When the item came back (or was registered as lost). */
  ended_at: string | null
  days_late: number
  late_fee: string
  damage_fee: string
  amount: string
  billed_to_guardian: boolean
  created_at: string
  paid_at: string | null
  payment_method: CounterMethod | 'online' | ''
  waive_reason: string
  closed_at: string | null
}

export interface StaffFine extends Fine {
  member: { id: number; full_name: string; cpf: string }
  handled_by: string
  /** Only in the "+4 / +8 semanas" lists: who to contact (the guardian for minors). */
  contact: { name: string; phone: string; email: string; is_guardian: boolean } | null
}

export type FineFilter = 'pending' | 'open' | 'weeks4' | 'weeks8' | 'closed'

export interface LibraryFinesPage {
  count: number
  next: string | null
  previous: string | null
  results: StaffFine[]
  counts: Record<FineFilter, number>
  /** Total of unpaid fines. */
  owed: string
}

const lib = (libraryId: number) => `/libraries/${libraryId}`

export const finesApi = {
  mine: () => api<Fine[]>('/fines/'),
  payOnline: (fineId: number) => api<Fine>(`/fines/${fineId}/pay-online/`, 'POST'),
  library: (libraryId: number, filters: { status: FineFilter; q: string; page: number }) => {
    const params = new URLSearchParams({ status: filters.status })
    if (filters.q) params.set('q', filters.q)
    if (filters.page > 1) params.set('page', String(filters.page))
    return api<LibraryFinesPage>(`${lib(libraryId)}/fines/?${params}`)
  },
  confirm: (libraryId: number, fineId: number) =>
    api<StaffFine>(`${lib(libraryId)}/fines/${fineId}/confirm/`, 'POST'),
  pay: (libraryId: number, fineId: number, method: CounterMethod) =>
    api<StaffFine>(`${lib(libraryId)}/fines/${fineId}/pay/`, 'POST', { method }),
  waive: (libraryId: number, fineId: number, reason: string) =>
    api<StaffFine>(`${lib(libraryId)}/fines/${fineId}/waive/`, 'POST', { reason }),
}
