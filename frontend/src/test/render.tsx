import { MantineProvider } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { vi } from 'vitest'

import type { Membership, StaffRole, StaffRoleEntry } from '../api/auth'

import { AuthProvider } from '../auth/AuthContext'
import { LibraryProvider } from '../auth/LibraryProvider'
import { cssVariablesResolver, theme } from '../theme'

export function renderWithProviders(ui: ReactElement, { route = '/' } = {}) {
  return render(
    <MantineProvider theme={theme} cssVariablesResolver={cssVariablesResolver}>
      <Notifications />
      <MemoryRouter initialEntries={[route]}>
        <AuthProvider>
          <LibraryProvider>{ui}</LibraryProvider>
        </AuthProvider>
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
 * The library's public page (loaded by every screen) answers LIBRARY unless given.
 */
export function mockApi(handlers: Record<string, Handler>) {
  const all: Record<string, Handler> = { 'GET /api/library/': { body: LIBRARY }, ...handlers }
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const key = `${init.method ?? 'GET'} ${String(input)}`
    const handler = all[key]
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
  staff_role: null as StaffRoleEntry | null,
  membership: { status: 'member', rejection_reason: null } as Membership,
  profile_complete: true,
  pending_documents: [],
  is_minor: false,
  guardian: null,
  language: 'pt-br' as const,
  email_reminders: true,
  pending_email: '',
}

/** MARIA with a staff role (and, unless `member` is false, also a member). */
export function staffUser(role: StaffRole, { member = true, pending = 0, privacy = 0 } = {}) {
  return {
    ...MARIA,
    staff_role: { role, pending_requests: pending, open_privacy_requests: privacy },
    membership: { status: member ? 'member' : 'none', rejection_reason: null } as Membership,
  }
}

/** GET /api/library/: the library's public page. */
export const LIBRARY = {
  id: 1,
  name: 'Biblioteca Central',
  phone: '1133334444',
  email: 'contato@central.example',
  cep: '01310100',
  street: 'Avenida Paulista',
  number: '1000',
  complement: '',
  neighborhood: 'Bela Vista',
  city: 'São Paulo',
  state: 'SP',
  branding: {
    name: 'Biblioteca Central',
    primary_color: null,
    palette: null,
    logo_url: null,
    favicon_url: null,
  },
  membership: { status: 'member', rejection_reason: null } as Membership,
}

/** GET /api/library/privacy/ (no DPO unless given). */
export function privacyInfo(overrides: Record<string, unknown> = {}) {
  return {
    body: {
      library: { name: 'Biblioteca Central', email: 'contato@central.example' },
      dpo: null,
      can_request: true,
      kinds: [],
      requests: [],
      ...overrides,
    },
  }
}
