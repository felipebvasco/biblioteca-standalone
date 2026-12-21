import { describe, expect, it } from 'vitest'

import type { User } from '../api/auth'
import { MARIA, staffUser } from '../test/render'
import { buildContexts, pickContext } from './contexts'

const user = (overrides: Partial<User>): User => ({ ...MARIA, ...overrides })

describe('contexts', () => {
  it('a member only has the member view', () => {
    expect(buildContexts(user({})).map((c) => c.id)).toEqual(['member'])
  })

  it('someone waiting for approval (or refused) has the account view', () => {
    for (const status of ['pending', 'rejected'] as const) {
      const contexts = buildContexts(user({ membership: { status, rejection_reason: null } }))
      expect(contexts.map((c) => c.id)).toEqual(['account'])
    }
  })

  it('staff-only accounts have only the staff view', () => {
    expect(buildContexts(staffUser('owner', { member: false })).map((c) => c.id)).toEqual([
      'staff',
    ])
  })

  it('lists the staff view before the member area, with the badge counts', () => {
    const contexts = buildContexts(staffUser('manager', { pending: 3, privacy: 1 }))
    expect(contexts).toEqual([
      { kind: 'staff', id: 'staff', role: 'manager', pendingRequests: 3, openPrivacyRequests: 1 },
      { kind: 'member', id: 'member' },
    ])
  })

  it('keeps the saved choice when it still exists', () => {
    const contexts = buildContexts(staffUser('worker'))
    expect(pickContext(contexts, 'member').id).toBe('member')
    expect(pickContext(contexts, 'platform').id).toBe('staff')
    expect(pickContext(buildContexts(user({})), 'staff').id).toBe('member')
  })
})
