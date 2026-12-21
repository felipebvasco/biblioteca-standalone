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
  library: { name: string; email: string }
  dpo: Dpo | null
  /** Anyone logged in may make requests (the DPO is public). */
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

/** The DPO and how many members accepted the privacy policy in force. */
export interface DpoPanel {
  dpo: Dpo | null
  policy_version: number | null
  /** Current members who accepted the version in force, out of `members`. */
  accepted_by: number
  members: number
  /** Owners edit the DPO; managers only see it. */
  can_edit: boolean
}

const base = '/library/privacy'

export const privacyApi = {
  info: () => api<LibraryPrivacy>(`${base}/`),
  ask: (data: { kind: string; description: string }) =>
    api<MyDataRequest>(`${base}/requests/`, 'POST', data),

  requests: (status: RequestFilter, page = 1) =>
    api<StaffRequestPage>(`${base}/manage/requests/?status=${status}&page=${page}`),
  request: (id: number) =>
    api<StaffDataRequestDetail>(`${base}/manage/requests/${id}/`),
  saveDraft: (id: number, draft_answer: string) =>
    api<StaffDataRequestDetail>(`${base}/manage/requests/${id}/`, 'PATCH', {
      draft_answer,
    }),
  changeStatus: (id: number, status: RequestStatus, answer = '') =>
    api<StaffDataRequestDetail>(`${base}/manage/requests/${id}/status/`, 'POST', {
      status,
      answer,
    }),
  dpo: () => api<DpoPanel>(`${base}/manage/dpo/`),
  saveDpo: (data: Dpo) =>
    api<Dpo>(`${base}/manage/dpo/`, 'PUT', data),
}
