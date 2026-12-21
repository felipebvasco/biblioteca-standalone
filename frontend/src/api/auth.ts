import { api } from './client'
import type { PendingDocument } from './legal'

export type StaffRole = 'owner' | 'manager' | 'worker'

/** The person's staff role in the library, with the counts shown as menu badges. */
export interface StaffRoleEntry {
  role: StaffRole
  /** Membership requests of members aged 15-17 waiting for approval. */
  pending_requests: number
  /** Open LGPD data requests (owners and managers; 0 for workers). */
  open_privacy_requests: number
}

/**
 * The person's standing as a member: member; pending or rejected (ages 15-17, waiting for
 * staff approval); none (staff-only accounts); anonymous (not logged in, library page only).
 */
export type MembershipStatus = 'member' | 'pending' | 'rejected' | 'none' | 'anonymous'

export interface Membership {
  status: MembershipStatus
  rejection_reason: string | null
}

export interface User {
  id: number
  cpf: string
  full_name: string
  email: string
  email_verified: boolean
  birth_date: string
  phone: string
  cep: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
  staff_role: StaffRoleEntry | null
  membership: Membership
  profile_complete: boolean
  pending_documents: PendingDocument[]
  is_minor: boolean
  guardian: Guardian | null
  /** Language of the person's emails; empty until they pick one. */
  language: EmailLanguage | ''
  /** Off: no due-date reminders or receipts (line arrivals and fines are always sent). */
  email_reminders: boolean
  /** New email waiting for the person to open the link sent to it ('' when none). */
  pending_email: string
}

/** The login answer: the user, and whether logging in cancelled a pending deletion. */
export type LoginResult = User & { deletion_cancelled?: boolean }

/** Contact data the person changes themselves (name and birth date only at a library). */
export interface ContactData {
  phone: string
  cep: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
}

export type DeletionBlockerCode = 'open_loan' | 'unpaid_fine' | 'staff_role'

export interface DeletionBlocker {
  code: DeletionBlockerCode
  library: string
  count: number
  /** Total of the unpaid fines ("12.50"), for unpaid_fine. */
  amount: string | null
  role?: StaffRole
}

export interface DeletionCheck {
  blockers: DeletionBlocker[]
  grace_days: number
}

export type EmailLanguage = 'pt-br' | 'en'

export interface Preferences {
  language?: EmailLanguage
  email_reminders?: boolean
}

export type GuardianRelationship = 'father' | 'mother' | 'legal_guardian' | 'other'

export interface Guardian {
  full_name: string
  cpf: string
  phone: string
  email: string
  relationship: GuardianRelationship
}

export interface RegisterData {
  cpf: string
  full_name: string
  email: string
  birth_date: string
  phone: string
  cep: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
  password: string
  accepted_document_ids: number[]
  /** Required for people aged 15-17. */
  guardian?: Guardian
}

export interface Address {
  cep: string
  street: string
  neighborhood: string
  city: string
  state: string
}

interface Detail {
  detail: string
}

export const authApi = {
  me: () => api<User>('/auth/me/'),
  updatePreferences: (data: Preferences) => api<User>('/auth/me/preferences/', 'PATCH', data),
  updateContact: (data: Partial<ContactData>) => api<User>('/auth/me/', 'PATCH', data),
  requestEmailChange: (email: string) => api<User>('/auth/me/email/', 'POST', { email }),
  cancelEmailChange: () => api<User>('/auth/me/email/', 'DELETE'),
  confirmEmailChange: (uid: string, token: string) =>
    api<Detail>('/auth/confirm-email/', 'POST', { uid, token }),
  exportUrl: (kind: 'pdf' | 'json') => `/api/auth/me/export/?kind=${kind}`,
  deletionCheck: () => api<DeletionCheck>('/auth/me/delete/'),
  deleteAccount: (password: string) =>
    api<{ deletion_date: string }>('/auth/me/delete/', 'POST', { password }),
  login: (cpf: string, password: string, rememberMe: boolean) =>
    api<LoginResult>('/auth/login/', 'POST', { cpf, password, remember_me: rememberMe }),
  logout: () => api<void>('/auth/logout/', 'POST'),
  register: (data: RegisterData) => api<Detail>('/auth/register/', 'POST', data),
  verifyEmail: (uid: string, token: string) =>
    api<Detail>('/auth/verify-email/', 'POST', { uid, token }),
  resendVerification: (email: string) =>
    api<Detail>('/auth/resend-verification/', 'POST', { email }),
  requestPasswordReset: (email: string) => api<Detail>('/auth/password-reset/', 'POST', { email }),
  confirmPasswordReset: (uid: string, token: string, newPassword: string) =>
    api<Detail>('/auth/password-reset/confirm/', 'POST', {
      uid,
      token,
      new_password: newPassword,
    }),
  lookupCep: (cep: string) => api<Address>(`/cep/${cep}/`),
}
