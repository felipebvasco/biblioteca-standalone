import { api } from './client'
import type { CopyCondition } from './catalog'
import type { FineStatus, StaffFine } from './fines'

export type LoanStatus = 'requested' | 'active' | 'returned' | 'cancelled' | 'expired' | 'lost'

export interface Loan {
  id: number
  status: LoanStatus
  status_display: string
  library: { id: number; name: string }
  item: {
    kind: 'book' | 'issue'
    /** Book id, or the magazine id for an issue. */
    id: number
    issue_id?: number
    title: string
    /** Authors (book) or issue number. */
    detail: string
    cover_url: string
  }
  registration_number: number
  requested_at: string
  hold_until: string
  picked_up_at: string | null
  due_date: string | null
  renewals: number
  renewals_left: number
  can_renew: boolean
  /** The copy was set aside for the person from a waiting line. */
  from_reservation: boolean
  /** Someone is in line for this title: no online renewal. */
  someone_waiting: boolean
  /** While the item is late: the fine so far, payable once it is back. */
  accrued_fee: string | null
  /** The fine charged when the loan ended, if any. */
  fine: { id: number; amount: string; status: FineStatus } | null
  returned_at: string | null
  closed_at: string | null
}

export interface StaffLoan extends Loan {
  member: { id: number; full_name: string; cpf: string }
  condition: CopyCondition
  /** The item's replacement value (or the library's default): base for damage and loss. */
  replacement_value: string
}

/** The person's own open loan of a book or issue, shown on its page. */
export interface MyLoan {
  id: number
  status: 'requested' | 'active'
  hold_until: string
  due_date: string | null
}

/** Why a person in line would be skipped right now (they keep their place). */
export interface LineBlock {
  code: string
  message: string
}

/** The person's own place in line for a book or issue, shown on its page. */
export interface MyReservation {
  id: number
  position: number
  blocked: LineBlock | null
}

export interface Reservation {
  id: number
  status: 'waiting' | 'fulfilled' | 'cancelled'
  library: { id: number; name: string }
  item: Loan['item']
  created_at: string
  position: number
  blocked: LineBlock | null
}

export interface StaffReservation extends Reservation {
  member: { id: number; full_name: string; cpf: string }
}

/** A title with people in line, for the staff Filas page. */
export interface QueueSummary {
  item: Loan['item']
  waiting: number
  waiting_since: string
  copies: {
    total: number
    free: number
    on_loan: number
    awaiting_pickup: number
    /** Damaged, under repair or lost. */
    unavailable: number
  }
  /** Earliest due date among its loans: when the first person will likely get a copy. */
  next_due: string | null
}

export type LoanFilter = 'all' | 'active' | 'requested' | 'soon' | 'overdue'

export interface LibraryLoansPage {
  count: number
  next: string | null
  previous: string | null
  results: StaffLoan[]
  counts: Record<LoanFilter, number>
}

export type MemberFilter = 'all' | 'active' | 'late' | 'fines' | 'blocked' | 'minor' | 'inactive'
export type MemberSort = 'name' | 'loans' | 'reservations' | 'last_loan' | 'joined'

/** A row of the staff Membros page. */
export interface MemberSummary {
  id: number
  full_name: string
  cpf: string
  is_minor: boolean
  is_late: boolean
  is_blocked: boolean
  /** Unpaid or awaiting confirmation; null when nothing is owed. */
  owed: string | null
  /** Borrowed something within the chosen period. */
  is_active: boolean
  loans_total: number
  reservations_total: number
  last_loan: string | null
  joined_at: string
}

export interface LibraryMembersPage {
  count: number
  next: string | null
  previous: string | null
  results: MemberSummary[]
  counts: Record<MemberFilter, number>
  period: number
}

export interface LoanSettings {
  loan_days: number
  renewals_allowed: number
  max_active: number
  pickup_days: number
  max_reservations: number
  default_replacement_value: string | number
  /** Days late until the fine reaches the replacement value. */
  fine_days: number
}

/** A named rule for some books or magazine titles; null fields follow the general rule. */
export interface LoanProfile {
  id: number
  name: string
  local_only: boolean
  loan_days: number | null
  renewals_allowed: number | null
  fine_days: number | null
  /** Active books and magazine titles using it. */
  items: number
}

export type LoanProfileInput = Omit<LoanProfile, 'id' | 'items'>

/** For members: what differs from the general rule (null = same). */
export interface LoanRule {
  local_only: boolean
  loan_days: number | null
  renewals_allowed: number | null
}

export interface MemberPanel {
  member: { id: number; full_name: string; cpf: string; is_minor: boolean; has_photo: boolean }
  /** The member's current digital card at this library. */
  card: { number: string }
  loans: StaffLoan[]
  max_active: number
  has_overdue: boolean
  fines: StaffFine[]
  /** The member's active block in this library, if any. */
  block: MemberBlock | null
  /** Earlier blocks (ended or lifted), newest first, at most 5. */
  past_blocks: MemberBlock[]
}

/** A block by staff: no requesting, renewing or joining lines in this library. */
export interface MemberBlock {
  id: number
  reason: string
  /** The last blocked day; null = until lifted. */
  ends_on: string | null
  created_at: string
  created_by: string
  lifted_at: string | null
  lifted_by: string | null
}

export interface CopyLookup {
  id: number
  registration_number: number
  title: string
  detail: string
  kind: 'book' | 'issue'
  condition: CopyCondition
  is_active: boolean
  loan: StaffLoan | null
}

export interface ConditionEntry {
  id: number
  condition: CopyCondition
  previous: CopyCondition | ''
  source: 'registered' | 'manual' | 'pickup' | 'return'
  source_display: string
  notes: string
  changed_by: string
  member: string
  created_at: string
}

const lib = (libraryId: number) => `/libraries/${libraryId}`

export const loansApi = {
  mine: (scope: 'current' | 'history' = 'current') =>
    api<Loan[]>(`/loans/${scope === 'history' ? '?scope=history' : ''}`),
  requestBook: (libraryId: number, bookId: number) =>
    api<Loan>(`${lib(libraryId)}/books/${bookId}/loan/`, 'POST'),
  requestIssue: (libraryId: number, issueId: number) =>
    api<Loan>(`${lib(libraryId)}/issues/${issueId}/loan/`, 'POST'),
  renew: (loanId: number) => api<Loan>(`/loans/${loanId}/renew/`, 'POST'),
  cancel: (loanId: number) => api<void>(`/loans/${loanId}/cancel/`, 'POST'),
  // Waiting lines
  myReservations: () => api<Reservation[]>('/reservations/'),
  reserveBook: (libraryId: number, bookId: number) =>
    api<Reservation>(`${lib(libraryId)}/books/${bookId}/reserve/`, 'POST'),
  reserveIssue: (libraryId: number, issueId: number) =>
    api<Reservation>(`${lib(libraryId)}/issues/${issueId}/reserve/`, 'POST'),
  leaveLine: (reservationId: number) => api<void>(`/reservations/${reservationId}/cancel/`, 'POST'),
  queue: (libraryId: number, kind: 'book' | 'issue', itemId: number) =>
    api<StaffReservation[]>(
      `${lib(libraryId)}/${kind === 'book' ? 'books' : 'issues'}/${itemId}/queue/`,
    ),
  queues: (libraryId: number, q: string) =>
    api<QueueSummary[]>(`${lib(libraryId)}/queues/${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  removeFromLine: (libraryId: number, reservationId: number) =>
    api<void>(`${lib(libraryId)}/reservations/${reservationId}/remove/`, 'POST'),
  settings: (libraryId: number) => api<LoanSettings>(`${lib(libraryId)}/loan-settings/`),
  updateSettings: (libraryId: number, data: Partial<LoanSettings>) =>
    api<LoanSettings>(`${lib(libraryId)}/loan-settings/`, 'PATCH', data),
  profiles: (libraryId: number) => api<LoanProfile[]>(`${lib(libraryId)}/loan-profiles/`),
  createProfile: (libraryId: number, data: LoanProfileInput) =>
    api<LoanProfile>(`${lib(libraryId)}/loan-profiles/`, 'POST', data),
  updateProfile: (libraryId: number, id: number, data: Partial<LoanProfileInput>) =>
    api<LoanProfile>(`${lib(libraryId)}/loan-profiles/${id}/`, 'PATCH', data),
  deleteProfile: (libraryId: number, id: number) =>
    api<void>(`${lib(libraryId)}/loan-profiles/${id}/`, 'DELETE'),
  // Circulation desk (staff)
  libraryLoans: (libraryId: number, filters: { status: LoanFilter; q: string; page: number }) => {
    const params = new URLSearchParams()
    if (filters.status !== 'all') params.set('status', filters.status)
    if (filters.q) params.set('q', filters.q)
    if (filters.page > 1) params.set('page', String(filters.page))
    const query = params.toString()
    return api<LibraryLoansPage>(`${lib(libraryId)}/loans/${query ? `?${query}` : ''}`)
  },
  libraryMembers: (
    libraryId: number,
    options: { filter: MemberFilter; q: string; period: number; sort: string; page: number },
  ) => {
    const params = new URLSearchParams()
    if (options.filter !== 'all') params.set('filter', options.filter)
    if (options.q) params.set('q', options.q)
    if (options.period !== 3) params.set('period', String(options.period))
    if (options.sort !== 'name') params.set('sort', options.sort)
    if (options.page > 1) params.set('page', String(options.page))
    const query = params.toString()
    return api<LibraryMembersPage>(`${lib(libraryId)}/members/${query ? `?${query}` : ''}`)
  },
  overview: (libraryId: number) =>
    api<{ pickups: StaffLoan[]; overdue: StaffLoan[] }>(`${lib(libraryId)}/circulation/`),
  findMembers: (libraryId: number, q: string) =>
    api<{ id: number; full_name: string; cpf: string; card_match?: boolean }[]>(
      `${lib(libraryId)}/circulation/members/?q=${encodeURIComponent(q)}`,
    ),
  member: (libraryId: number, userId: number) =>
    api<MemberPanel>(`${lib(libraryId)}/circulation/members/${userId}/`),
  findCopy: (libraryId: number, number: number) =>
    api<CopyLookup>(`${lib(libraryId)}/circulation/copies/${number}/`),
  pickup: (libraryId: number, loanId: number, data: { condition: CopyCondition; notes: string }) =>
    api<StaffLoan>(`${lib(libraryId)}/loans/${loanId}/pickup/`, 'POST', data),
  giveBack: (
    libraryId: number,
    loanId: number,
    data: { condition: CopyCondition; notes: string; charge?: number | null },
  ) => api<StaffLoan>(`${lib(libraryId)}/loans/${loanId}/return/`, 'POST', data),
  staffCancel: (libraryId: number, loanId: number) =>
    api<StaffLoan>(`${lib(libraryId)}/loans/${loanId}/staff-cancel/`, 'POST'),
  copyHistory: (libraryId: number, copyId: number) =>
    api<ConditionEntry[]>(`${lib(libraryId)}/copies/${copyId}/history/`),
}
