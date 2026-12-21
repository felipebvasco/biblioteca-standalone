import { describe, expect, it } from 'vitest'

import type { User } from '../api/auth'
import { MARIA } from '../test/render'
import { buildContexts, pickContext } from './contexts'

const user = (overrides: Partial<User>): User => ({ ...MARIA, ...overrides })

describe('contexts', () => {
  it('a new visitor only has the visitor context', () => {
    expect(buildContexts(user({})).map((c) => c.id)).toEqual(['visitor'])
  })

  it('lists platform, staff roles and memberships in that order', () => {
    const contexts = buildContexts(
      user({
        is_platform_admin: true,
        staff_roles: [
          {
            library_id: 1,
            library_name: 'A',
            role: 'worker',
            pending_requests: 0,
            open_privacy_requests: 0,
          },
        ],
        memberships: [{ library_id: 2, library_name: 'B', policy_pending: false }],
      }),
    )
    expect(contexts.map((c) => c.id)).toEqual(['platform', 'staff:1', 'member:2'])
  })

  it('keeps the saved choice when it still exists', () => {
    const contexts = buildContexts(
      user({
        staff_roles: [
          {
            library_id: 1,
            library_name: 'A',
            role: 'worker',
            pending_requests: 0,
            open_privacy_requests: 0,
          },
        ],
        memberships: [{ library_id: 2, library_name: 'B', policy_pending: false }],
      }),
    )
    expect(pickContext(contexts, 'member:2').id).toBe('member:2')
    expect(pickContext(contexts, 'staff:99').id).toBe('staff:1')
  })
})
