import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 1 }],
}

const REQUEST = {
  id: 9,
  status: 'pending',
  created_at: '2026-12-08T10:00:00-03:00',
  member: {
    full_name: 'Lucas Souza',
    cpf: '71428793860',
    birth_date: '2010-03-15',
    age: 16,
    email: 'lucas@example.com',
    phone: '11987650000',
  },
  guardian: {
    full_name: 'Joana Souza',
    cpf: '15350946056',
    phone: '11912345678',
    email: 'joana@example.com',
    relationship: 'mother',
    relationship_display: 'Mãe',
  },
}

function setup(extra: Record<string, unknown> = {}) {
  let decided = false
  const fetchMock = mockApi({
    'GET /api/auth/me/': { body: WORKER },
    'GET /api/libraries/2/membership-requests/': () => ({ body: decided ? [] : [REQUEST] }),
    'POST /api/libraries/2/membership-requests/9/approve/': () => {
      decided = true
      return { status: 204 }
    },
    'POST /api/libraries/2/membership-requests/9/reject/': () => {
      decided = true
      return { status: 204 }
    },
    ...extra,
  })
  renderWithProviders(<App />, { route: '/library/2/approvals' })
  return fetchMock
}

describe('ApprovalsPage', () => {
  it('shows the minor and the guardian, and approves only after confirming', async () => {
    const fetchMock = setup()

    expect(await screen.findByText('Lucas Souza')).toBeInTheDocument()
    expect(screen.getByText('Joana Souza (Mãe)')).toBeInTheDocument()
    expect(screen.getByText('714.287.938-60')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Aprovar' }))
    const dialog = await screen.findByRole('dialog')
    const confirm = within(dialog).getByRole('button', { name: 'Aprovar' })
    expect(confirm).toBeDisabled()
    await userEvent.click(within(dialog).getByRole('checkbox', { name: /autorizou presencialmente/ }))
    await userEvent.click(confirm)

    expect(await screen.findByText('Lucas Souza agora é membro')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/membership-requests/9/approve/')).toEqual(
      { guardian_authorized: true },
    )
    expect(await screen.findByText('Nenhum pedido aguardando aprovação.')).toBeInTheDocument()
  })

  it('refuses with a reason', async () => {
    const fetchMock = setup()

    await userEvent.click(await screen.findByRole('button', { name: 'Recusar' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText(/Motivo/), 'Responsável não veio')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Recusar' }))

    expect(await screen.findByText('Pedido de Lucas Souza recusado')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/membership-requests/9/reject/')).toEqual({
      reason: 'Responsável não veio',
    })
  })
})
