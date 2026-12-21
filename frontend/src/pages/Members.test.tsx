import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders } from '../test/render'

const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 0 }],
}
const COUNTS = { all: 2, active: 1, late: 1, fines: 1, blocked: 0, minor: 0, inactive: 1 }
const ANA = {
  id: 5,
  full_name: 'Ana Lima',
  cpf: '95249425267',
  is_minor: false,
  is_late: true,
  is_blocked: false,
  owed: '4.50',
  is_active: true,
  loans_total: 14,
  reservations_total: 6,
  last_loan: '2026-12-05',
  joined_at: '2025-03-11',
}
const ELISA = {
  ...ANA,
  id: 6,
  full_name: 'Elisa Moura',
  cpf: '28594031762',
  is_late: false,
  owed: null,
  is_active: false,
  loans_total: 3,
  reservations_total: 0,
  last_loan: '2026-04-02',
}

function page(results: unknown[]) {
  return { body: { count: results.length, next: null, previous: null, results, counts: COUNTS, period: 3 } }
}

describe('members page', () => {
  it('lists, filters, sorts and opens the Balcão panel', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/members/': page([ANA, ELISA]),
      'GET /api/libraries/2/members/?filter=inactive': page([ELISA]),
      'GET /api/libraries/2/members/?filter=inactive&sort=-loans': page([ELISA]),
      'GET /api/libraries/2/circulation/members/6/': {
        body: {
          member: {
            id: 6,
            full_name: 'Elisa Moura',
            cpf: '28594031762',
            is_minor: false,
            has_photo: false,
          },
          card: { number: '2291 4060' },
          loans: [],
          max_active: 5,
          has_overdue: false,
          fines: [],
          block: null,
          past_blocks: [],
        },
      },
    })
    renderWithProviders(<App />, { route: '/library/2/members' })
    expect(await screen.findByText('Ana Lima')).toBeInTheDocument()
    expect(screen.getByText('Atrasado')).toBeInTheDocument()
    expect(screen.getByText(/Multa R\$\s4,50/)).toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: 'Inativos · 1' }))
    expect(await screen.findByText('Inativo')).toBeInTheDocument()
    expect(screen.queryByText('Ana Lima')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Empréstimos/ }))
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).endsWith('?filter=inactive&sort=-loans')),
    ).toBe(true)

    await user.click(screen.getByRole('button', { name: /Elisa Moura/ }))
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByRole('button', { name: 'Bloquear membro' })).toBeInTheDocument()
    expect(within(dialog).getByText('Nenhum empréstimo ou pedido no momento.')).toBeInTheDocument()
  })
})
