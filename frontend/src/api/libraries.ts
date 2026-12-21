import type { Guardian, StaffRole } from './auth'
import { api } from './client'
import type { MemberBlock } from './loans'

export interface LibrarySummary {
  id: number
  name: string
  city: string
  state: string
  is_member: boolean
  /** The visitor's latest membership request (members aged 15-17). */
  request_status: 'pending' | 'approved' | 'rejected' | 'cancelled' | null
  rejection_reason: string | null
}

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

/** Joining answers 204 (member now) or 202 with this body (request sent for approval). */
export interface JoinResult {
  status: 'pending'
  detail: string
}

/** The member's own active block in one library. */
export interface MyBlock {
  id: number
  library_id: number
  library_name: string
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

export interface LibraryDetail extends AddressData {
  id: number
  name: string
  phone: string
  email: string
}

export interface PlatformLibrary extends LibraryDetail {
  cnpj: string
  is_active: boolean
  created_at: string
  owners: { full_name: string; email: string }[]
}

export interface PersonInvite {
  cpf: string
  full_name?: string
  email?: string
}

export type PlatformLibraryInput = Omit<
  PlatformLibrary,
  'id' | 'is_active' | 'created_at' | 'owners'
>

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
  get: (libraryId: number) => api<LibrarySchedule>(`/libraries/${libraryId}/schedule/`),
  saveWeek: (libraryId: number, days: WeekdayHours[]) =>
    api<LibrarySchedule>(`/libraries/${libraryId}/schedule/`, 'PUT', { days }),
  impact: (libraryId: number, date: string, endDate?: string) =>
    api<SpecialDayImpact>(
      `/libraries/${libraryId}/special-days/impact/${query({ date, end_date: endDate ?? '' })}`,
    ),
  addDay: (libraryId: number, data: SpecialDayInput) =>
    api<SpecialDayInput & { id: number }>(`/libraries/${libraryId}/special-days/`, 'POST', data),
  updateDay: (libraryId: number, id: number, data: Partial<SpecialDayInput>) =>
    api<SpecialDayInput & { id: number }>(
      `/libraries/${libraryId}/special-days/${id}/`,
      'PATCH',
      data,
    ),
  removeDay: (libraryId: number, id: number) =>
    api<void>(`/libraries/${libraryId}/special-days/${id}/`, 'DELETE'),
}

export const librariesApi = {
  list: (q = '') => api<LibrarySummary[]>(`/libraries/${query({ q })}`),
  detail: (id: number) => api<LibraryDetail>(`/libraries/${id}/`),
  /** The person's standing with one library: member, request pending or rejected. */
  membership: (id: number) => api<LibrarySummary>(`/libraries/${id}/membership/`),
  /** policyVersion: the library's privacy policy version the person read and accepted. */
  join: (id: number, policyVersion?: number) =>
    api<JoinResult | undefined>(
      `/libraries/${id}/join/`,
      'POST',
      policyVersion === undefined ? undefined : { policy_version: policyVersion },
    ),
  leave: (id: number) => api<void>(`/libraries/${id}/leave/`, 'POST'),

  staff: (libraryId: number) => api<StaffEntry[]>(`/libraries/${libraryId}/staff/`),
  addStaff: (libraryId: number, data: PersonInvite & { role: StaffRole }) =>
    api<StaffEntry>(`/libraries/${libraryId}/staff/`, 'POST', data),
  updateStaff: (
    libraryId: number,
    staffId: number,
    data: { role?: StaffRole; is_active?: boolean },
  ) => api<StaffEntry>(`/libraries/${libraryId}/staff/${staffId}/`, 'PATCH', data),
  sendPasswordLink: (libraryId: number, staffId: number) =>
    api<void>(`/libraries/${libraryId}/staff/${staffId}/send-password-link/`, 'POST'),

  requests: (libraryId: number) =>
    api<MembershipRequest[]>(`/libraries/${libraryId}/membership-requests/`),
  approveRequest: (libraryId: number, requestId: number) =>
    api<void>(`/libraries/${libraryId}/membership-requests/${requestId}/approve/`, 'POST', {
      guardian_authorized: true,
    }),
  rejectRequest: (libraryId: number, requestId: number, reason: string) =>
    api<void>(`/libraries/${libraryId}/membership-requests/${requestId}/reject/`, 'POST', {
      reason,
    }),

  myBlocks: () => api<MyBlock[]>('/blocks/'),
  block: (libraryId: number, userId: number, data: { reason: string; ends_on: string | null }) =>
    api<MemberBlock>(`/libraries/${libraryId}/members/${userId}/block/`, 'POST', data),
  liftBlock: (libraryId: number, blockId: number) =>
    api<MemberBlock>(`/libraries/${libraryId}/blocks/${blockId}/lift/`, 'POST'),
}

export const platformApi = {
  libraries: (q = '') => api<PlatformLibrary[]>(`/platform/libraries/${query({ q })}`),
  createLibrary: (data: PlatformLibraryInput & { owner: PersonInvite }) =>
    api<PlatformLibrary>('/platform/libraries/', 'POST', data),
  updateLibrary: (id: number, data: Partial<PlatformLibraryInput> & { is_active?: boolean }) =>
    api<PlatformLibrary>(`/platform/libraries/${id}/`, 'PATCH', data),
}
