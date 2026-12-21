import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const OWNER = { ...MARIA, staff_roles: [{ library_id: 1, library_name: 'Central', role: 'owner' }] }
const ME_AS_STAFF = {
  id: 10,
  user: { full_name: 'Maria da Silva', cpf: '52998224725', email: 'maria@example.com' },
  role: 'owner',
  is_active: true,
  invitation_pending: false,
  created_at: '2026-12-01T10:00:00Z',
}

describe('StaffPage', () => {
  it('lists staff with formatted CPF and status', async () => {
    mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/libraries/1/staff/': {
        body: [
          ME_AS_STAFF,
          {
            ...ME_AS_STAFF,
            id: 11,
            role: 'worker',
            invitation_pending: true,
            user: { full_name: 'João Souza', cpf: '11144477735', email: 'joao@example.com' },
          },
        ],
      },
    })
    renderWithProviders(<App />, { route: '/library/1/staff' })

    const row = (await screen.findByText('João Souza')).closest('tr')!
    expect(within(row).getByText('111.444.777-35')).toBeInTheDocument()
    expect(within(row).getByText('Convite pendente')).toBeInTheDocument()
  })

  it('invites a new person after the API asks for name and email', async () => {
    let attempts = 0
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/libraries/1/staff/': { body: [ME_AS_STAFF] },
      'POST /api/libraries/1/staff/': () => {
        attempts += 1
        return attempts === 1
          ? {
              status: 400,
              body: {
                code: 'account_data_required',
                detail: 'Nenhuma conta usa este CPF. Informe o nome e o e-mail da pessoa para convidá-la.',
              },
            }
          : { status: 201, body: { ...ME_AS_STAFF, id: 12 } }
      },
    })
    renderWithProviders(<App />, { route: '/library/1/staff' })

    await userEvent.click(await screen.findByRole('button', { name: 'Adicionar pessoa' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText(/CPF/), '11144477735')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Adicionar pessoa' }))
    expect(await within(dialog).findByText(/Nenhuma conta usa este CPF/)).toBeInTheDocument()

    await userEvent.type(within(dialog).getByLabelText('Nome completo'), 'João Souza')
    await userEvent.type(within(dialog).getByLabelText('E-mail'), 'joao@example.com')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Adicionar pessoa' }))

    expect(await screen.findByText('Pessoa adicionada à equipe.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/1/staff/')).toMatchObject({
      cpf: '11144477735',
      role: 'worker',
    })
  })

  it('shows the last-owner rule from the API', { timeout: 30_000 }, async () => {
    mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/libraries/1/staff/': { body: [ME_AS_STAFF] },
      'PATCH /api/libraries/1/staff/10/': {
        status: 400,
        body: {
          code: 'last_owner',
          detail: 'Uma biblioteca precisa ter sempre pelo menos um proprietário ativo.',
        },
      },
    })
    const user = userEvent.setup()
    renderWithProviders(<App />, { route: '/library/1/staff' })

    // Generous waits: under a full parallel run the menu can take over 3 s to open.
    const slow = { timeout: 10_000 }
    await user.click(
      await screen.findByRole('button', { name: 'Ações para Maria da Silva' }, slow),
    )
    await user.click(await screen.findByRole('menuitem', { name: 'Desativar' }, slow))

    expect(
      await screen.findByText('Uma biblioteca precisa ter sempre pelo menos um proprietário ativo.'),
    ).toBeInTheDocument()
  })
})
