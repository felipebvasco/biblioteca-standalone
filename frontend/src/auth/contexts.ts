import type { StaffRole, User } from '../api/auth'

/**
 * A "view" is one way of using the system. Staff who are also members switch between the
 * staff view and their member area in the header; everyone else has a single view.
 * - staff: the person's staff role in the library
 * - member: an active member
 * - account: logged in without a membership (staff-only accounts are always "staff"; this is
 *   for people aged 15-17 waiting for approval, or refused)
 */
export type AppContext =
  | {
      kind: 'staff'
      id: 'staff'
      role: StaffRole
      pendingRequests: number
      openPrivacyRequests: number
    }
  | { kind: 'member'; id: 'member' }
  | { kind: 'account'; id: 'account' }

export function buildContexts(user: User): AppContext[] {
  const contexts: AppContext[] = []
  if (user.staff_role) {
    contexts.push({
      kind: 'staff',
      id: 'staff',
      role: user.staff_role.role,
      pendingRequests: user.staff_role.pending_requests,
      openPrivacyRequests: user.staff_role.open_privacy_requests,
    })
  }
  if (user.membership.status === 'member') contexts.push({ kind: 'member', id: 'member' })
  if (contexts.length === 0) contexts.push({ kind: 'account', id: 'account' })
  return contexts
}

/** The saved choice if it still exists, otherwise the first view (staff before member). */
export function pickContext(contexts: AppContext[], savedId: string | null): AppContext {
  return contexts.find((c) => c.id === savedId) ?? contexts[0]
}
