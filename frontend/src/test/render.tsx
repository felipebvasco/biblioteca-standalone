import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import { AuthProvider } from '../auth/AuthContext'
import { cssVariablesResolver, theme } from '../theme'

export function renderWithProviders(ui: ReactElement, { route = '/' } = {}) {
  return render(
    <MantineProvider theme={theme} cssVariablesResolver={cssVariablesResolver}>
      <Notifications />
      <MemoryRouter initialEntries={[route]}>
        <AuthProvider>{ui}</AuthProvider>
      </MemoryRouter>
    </MantineProvider>,
  )
}

export interface FakeResponse {
  status?: number
  body?: unknown
}

type Handler = FakeResponse | ((init: RequestInit) => FakeResponse)

/**
 * Replace fetch with a fake API. Keys are "METHOD /path" (e.g. "POST /api/auth/login/").
 * Unknown requests fail the test loudly. Returns the mock to inspect calls.
 */
export function mockApi(handlers: Record<string, Handler>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${String(input)}`
    const handler = handlers[key]
    if (!handler) throw new Error(`Unexpected request: ${key}`)
    const { status = 200, body } = typeof handler === 'function' ? handler(init) : handler
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => body,
    } as Response
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export function requestBody(fetchMock: ReturnType<typeof mockApi>, key: string): unknown {
  const call = fetchMock.mock.calls.find(
    ([input, init]) => `${init?.method ?? 'GET'} ${String(input)}` === key,
  )
  if (!call) throw new Error(`No request: ${key}`)
  return JSON.parse(String(call[1]?.body))
}

export const NOT_LOGGED_IN: FakeResponse = {
  status: 403,
  body: { detail: 'Authentication credentials were not provided.' },
}

export const MARIA = {
  id: 1,
  cpf: '52998224725',
  full_name: 'Maria da Silva',
  email: 'maria@example.com',
  email_verified: true,
  birth_date: '1990-05-20',
  phone: '11987654321',
  cep: '01310100',
  street: 'Avenida Paulista',
  number: '1000',
  complement: '',
  neighborhood: 'Bela Vista',
  city: 'São Paulo',
  state: 'SP',
  is_platform_admin: false,
  staff_roles: [],
  memberships: [],
  profile_complete: true,
  pending_documents: [],
  is_minor: false,
  guardian: null,
  language: 'pt-br' as const,
  email_reminders: true,
  pending_email: '',
}

/** GET /api/libraries/<id>/privacy/ for a library (no policy of its own unless given). */
export function privacyInfo(libraryId: number, overrides: Record<string, unknown> = {}) {
  return {
    body: {
      library: { id: libraryId, name: 'Biblioteca Central', email: 'contato@central.example' },
      dpo: null,
      policy: null,
      accepted_at: null,
      is_member: false,
      can_request: false,
      kinds: [],
      requests: [],
      ...overrides,
    },
  }
}
