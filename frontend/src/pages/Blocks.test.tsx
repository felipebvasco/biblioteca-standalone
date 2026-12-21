import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const MEMBER = { ...MARIA, membership: { status: 'member' as const, rejection_reason: null } }
const WORKER = {
  ...MARIA,
  staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
}
const CARLA = { id: 5, full_name: 'Carla Teste', cpf: '01311054693' }
const BLOCK = {
  id: 9,
  reason: 'Danificou dois livros',
  ends_on: '2026-12-31',
  created_at: '2026-12-10T10:00:00-03:00',
  created_by: 'Maria da Silva',
  lifted_at: null,
  lifted_by: null,
}

function panel(block: typeof BLOCK | null) {
  return {
    member: { ...CARLA, is_minor: false, has_photo: false },
    card: { number: '2291 4060' },
    loans: [],
    max_active: 5,
    has_overdue: false,
    fines: [],
    block,
    past_blocks: [],
  }
}

describe('member blocks', () => {
  it('staff block a member from the Balcão and lift the block', async () => {
    const user = userEvent.setup()
    let block: typeof BLOCK | null = null
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/library/circulation/': { body: { pickups: [], overdue: [], totals: { pickups: 0, overdue: 0 } } },
      'GET /api/library/circulation/members/?q=Carla': { body: [CARLA] },
      'GET /api/library/circulation/members/5/': () => ({ body: panel(block) }),
      'POST /api/library/members/5/block/': () => {
        block = BLOCK
        return { status: 201, body: BLOCK }
      },
      'POST /api/library/blocks/9/lift/': () => {
        block = null
        return { body: { ...BLOCK, lifted_at: '2026-12-11T10:00:00-03:00' } }
      },
    })
    renderWithProviders(<App />, { route: '/staff/circulation' })
    await user.type(await screen.findByRole('textbox', { name: 'Buscar membro' }), 'Carla')
    await user.click(await screen.findByRole('button', { name: /Carla Teste/ }))
    await user.click(await screen.findByRole('button', { name: 'Bloquear membro' }))

    const dialog = await screen.findByRole('dialog')
    const confirm = within(dialog).getByRole('button', { name: 'Bloquear' })
    expect(confirm).toBeDisabled()
    await user.type(within(dialog).getByRole('textbox', { name: /Motivo/ }), 'Danificou dois livros')
    // Typed as DD/MM/AAAA whatever the browser's language.
    const until = within(dialog).getByRole('textbox', { name: /Bloqueado até/ })
    await user.type(until, '31122099')
    expect(until).toHaveValue('31/12/2099')
    await user.click(confirm)
    expect(await screen.findByText('Carla Teste foi bloqueado(a).')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/library/members/5/block/')).toEqual({
      reason: 'Danificou dois livros',
      ends_on: '2099-12-31',
    })

    expect(await screen.findByText('Membro bloqueado nesta biblioteca')).toBeInTheDocument()
    expect(screen.getByText('Até 31/12/2026 (inclusive).')).toBeInTheDocument()
    expect(screen.getByText('Motivo: Danificou dois livros')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Desbloquear' }))
    expect(await screen.findByText('Carla Teste foi desbloqueado(a).')).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Bloquear membro' })).toBeInTheDocument()
  })

  it('a blocked member sees why on My loans', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/fines/': { body: [] },
      'GET /api/reservations/': { body: [] },
      'GET /api/loans/': { body: [] },
      'GET /api/blocks/': {
        body: [
          {
            id: 9,
            library_id: 2,
            library_name: 'Central',
            reason: 'Danificou dois livros',
            ends_on: null,
            created_at: BLOCK.created_at,
          },
        ],
      },
    })
    renderWithProviders(<App />, { route: '/loans' })
    expect(await screen.findByText('A Biblioteca Central bloqueou sua conta')).toBeInTheDocument()
    expect(screen.getByText('Motivo: Danificou dois livros')).toBeInTheDocument()
  })
})
