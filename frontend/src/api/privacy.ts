import type { Page } from './catalog'
import { api } from './client'

export type RequestStatus = 'received' | 'in_review' | 'answered' | 'refused'
export type RequestFilter = 'open' | 'due' | 'closed' | 'all'

export interface Dpo {
  name: string
  email: string
  /** Digits only; '' when not given. */
  phone: string
}

/** A version of the library's policy, in the active language. */
export interface LibraryPolicy {
  version: number
  published_at: string
  content: string
  changes: string
}

export interface MyDataRequest {
  id: number
  kind: string
  kind_label: string
  description: string
  status: RequestStatus
  status_label: string
  created_at: string
  /** Date (YYYY-MM-DD) the library must answer by. */
  due_on: string
  answer: string
  closed_at: string | null
}

export interface LibraryPrivacy {
  library: { id: number; name: string; email: string }
  dpo: Dpo | null
  policy: LibraryPolicy | null
  accepted_at: string | null
  is_member: boolean
  /** Current and former members may make requests. */
  can_request: boolean
  kinds: { value: string; label: string; description_required: boolean }[]
  requests: MyDataRequest[]
}

export interface StaffDataRequest {
  id: number
  member: { id: number; name: string; card: string | null }
  kind: string
  kind_label: string
  status: RequestStatus
  status_label: string
  created_at: string
  due_on: string
  /** Days until the deadline (negative when late); null once closed. */
  days_left: number | null
  closed_at: string | null
}

export interface StaffDataRequestDetail extends StaffDataRequest {
  description: string
  draft_answer: string
  answer: string
  closed_by: string | null
  updates: { status: RequestStatus; status_label: string; created_at: string; by: string | null }[]
}

export interface StaffRequestPage extends Page<StaffDataRequest> {
  counts: Record<RequestFilter, number>
}

export interface PolicyAdmin {
  version: number
  published_at: string
  published_by: string | null
  content_pt: string
  content_en: string
  changes_pt: string
  changes_en: string
}

export interface PolicyPanel {
  current: PolicyAdmin | null
  versions: { version: number; published_at: string }[]
  /** Current members who accepted the version in force, out of `members`. */
  accepted_by: number
  members: number
}

export type PolicyInput = Pick<
  PolicyAdmin,
  'content_pt' | 'content_en' | 'changes_pt' | 'changes_en'
>

const base = (libraryId: number) => `/libraries/${libraryId}/privacy`

export const privacyApi = {
  info: (libraryId: number) => api<LibraryPrivacy>(`${base(libraryId)}/`),
  version: (libraryId: number, version: number) =>
    api<LibraryPolicy>(`${base(libraryId)}/policy/${version}/`),
  accept: (libraryId: number, version: number) =>
    api<{ version: number }>(`${base(libraryId)}/accept/`, 'POST', { version }),
  ask: (libraryId: number, data: { kind: string; description: string }) =>
    api<MyDataRequest>(`${base(libraryId)}/requests/`, 'POST', data),

  requests: (libraryId: number, status: RequestFilter, page = 1) =>
    api<StaffRequestPage>(`${base(libraryId)}/manage/requests/?status=${status}&page=${page}`),
  request: (libraryId: number, id: number) =>
    api<StaffDataRequestDetail>(`${base(libraryId)}/manage/requests/${id}/`),
  saveDraft: (libraryId: number, id: number, draft_answer: string) =>
    api<StaffDataRequestDetail>(`${base(libraryId)}/manage/requests/${id}/`, 'PATCH', {
      draft_answer,
    }),
  changeStatus: (libraryId: number, id: number, status: RequestStatus, answer = '') =>
    api<StaffDataRequestDetail>(`${base(libraryId)}/manage/requests/${id}/status/`, 'POST', {
      status,
      answer,
    }),
  policy: (libraryId: number) => api<PolicyPanel>(`${base(libraryId)}/manage/policy/`),
  publish: (libraryId: number, data: PolicyInput) =>
    api<PolicyAdmin>(`${base(libraryId)}/manage/policy/`, 'POST', data),
  dpo: (libraryId: number) => api<{ dpo: Dpo | null }>(`${base(libraryId)}/manage/dpo/`),
  saveDpo: (libraryId: number, data: Dpo) =>
    api<Dpo>(`${base(libraryId)}/manage/dpo/`, 'PUT', data),
}
