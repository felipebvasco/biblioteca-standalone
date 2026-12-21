import type { Guardian, Membership, StaffRole } from './auth'
import type { Branding } from './branding'
import { api } from './client'
import type { MemberBlock } from './loans'

export interface MembershipRequest {
  id: number
  status: 'pending'
  created_at: string
  member: {
    full_name: string
    cpf: string
    birth_date: string
    age: number
    email: string
    phone: string
  }
  guardian: (Guardian & { relationship_display: string }) | null
}

/** Becoming a member answers 204 (member now) or 202 with this body (request sent). */
export interface JoinResult {
  status: 'pending'
  detail: string
}

/** The member's own active block. */
export interface MyBlock {
  id: number
  reason: string
  ends_on: string | null
  created_at: string
}

export interface AddressData {
  cep: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
}

/** The library's public data (anyone can read it, also before logging in). */
export interface LibraryDetail extends AddressData {
  id: number
  name: string
  phone: string
  email: string
  branding: Branding
  /** The reader's standing as a member ("anonymous" when not logged in). */
  membership: Membership
}

/** The registration data owners edit (name, CNPJ, address, contact). */
export interface LibraryRegistration extends AddressData {
  id: number
  name: string
  cnpj: string
  phone: string
  email: string
  created_at: string
}

export interface PersonInvite {
  cpf: string
  full_name?: string
  email?: string
}

export type LibraryRegistrationInput = Omit<LibraryRegistration, 'id' | 'created_at'>

export interface StaffEntry {
  id: number
  user: { full_name: string; cpf: string; email: string }
  role: StaffRole
  is_active: boolean
  invitation_pending: boolean
  created_at: string
}

const query = (params: Record<string, string>) => {
  const search = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== ''))
  const text = search.toString()
  return text ? `?${text}` : ''
}

export interface WeekdayHours {
  /** 0 = Monday ... 6 = Sunday. */
  weekday: number
  /** "HH:MM"; null when closed that weekday. */
  opens: string | null
  closes: string | null
}

/** A national holiday (closed, or opened with its own hours) or a day the library added. */
export interface UpcomingDay {
  kind: 'national' | 'library'
  /** The library's entry: its own day, or its opening on a national holiday. */
  id: number | null
  date: string
  end_date: string | null
  name: string
  opens: string | null
  closes: string | null
  usual_opens?: string | null
  usual_closes?: string | null
}

export interface LibrarySchedule {
  weekly: WeekdayHours[]
  status: {
    open_now: boolean
    closes_at: string | null
    next_opening: { date: string; opens: string } | null
  }
  upcoming: UpcomingDay[]
  can_edit: boolean
}

export interface SpecialDayInput {
  date: string
  end_date?: string | null
  opens?: string | null
  closes?: string | null
  reason?: string
  for_holiday?: boolean
}

export interface SpecialDayImpact {
  returns: number
  pickups: number
  moves_to: string
}

export const scheduleApi = {
  get: () => api<LibrarySchedule>(`/library/schedule/`),
  saveWeek: (days: WeekdayHours[]) =>
    api<LibrarySchedule>(`/library/schedule/`, 'PUT', { days }),
  impact: (date: string, endDate?: string) =>
    api<SpecialDayImpact>(
      `/library/special-days/impact/${query({ date, end_date: endDate ?? '' })}`,
    ),
  addDay: (data: SpecialDayInput) =>
    api<SpecialDayInput & { id: number }>(`/library/special-days/`, 'POST', data),
  updateDay: (id: number, data: Partial<SpecialDayInput>) =>
    api<SpecialDayInput & { id: number }>(
      `/library/special-days/${id}/`,
      'PATCH',
      data,
    ),
  removeDay: (id: number) =>
    api<void>(`/library/special-days/${id}/`, 'DELETE'),
}

export const librariesApi = {
  detail: () => api<LibraryDetail>('/library/'),
  /** Staff-only accounts, and members aged 15-17 asking again after a refusal. */
  becomeMember: () => api<JoinResult | undefined>('/library/membership/', 'POST'),
  registration: () => api<LibraryRegistration>('/library/registration/'),
  updateRegistration: (data: Partial<LibraryRegistrationInput>) =>
    api<LibraryRegistration>('/library/registration/', 'PATCH', data),

  staff: () => api<StaffEntry[]>(`/library/staff/`),
  addStaff: (data: PersonInvite & { role: StaffRole }) =>
    api<StaffEntry>(`/library/staff/`, 'POST', data),
  updateStaff: (
    staffId: number,
    data: { role?: StaffRole; is_active?: boolean },
  ) => api<StaffEntry>(`/library/staff/${staffId}/`, 'PATCH', data),
  sendPasswordLink: (staffId: number) =>
    api<void>(`/library/staff/${staffId}/send-password-link/`, 'POST'),

  requests: () =>
    api<MembershipRequest[]>(`/library/membership-requests/`),
  approveRequest: (requestId: number) =>
    api<void>(`/library/membership-requests/${requestId}/approve/`, 'POST', {
      guardian_authorized: true,
    }),
  rejectRequest: (requestId: number, reason: string) =>
    api<void>(`/library/membership-requests/${requestId}/reject/`, 'POST', {
      reason,
    }),

  myBlocks: () => api<MyBlock[]>('/blocks/'),
  block: (userId: number, data: { reason: string; ends_on: string | null }) =>
    api<MemberBlock>(`/library/members/${userId}/block/`, 'POST', data),
  liftBlock: (blockId: number) =>
    api<MemberBlock>(`/library/blocks/${blockId}/lift/`, 'POST'),
}
