import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, NOT_LOGGED_IN, mockApi, renderWithProviders, requestBody } from '../test/render'
import { DELETION_DATE_KEY } from '../utils/deletion'

const MEMBER = { ...MARIA, membership: { status: 'member' as const, rejection_reason: null } }
const NO_BLOCKERS = { body: { blockers: [], grace_days: 30 } }

describe('my profile', () => {
  it('shows personal data read-only and saves contact data', async () => {
    const user = userEvent.setup()
    let me = { ...MEMBER }
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({ body: me }),
      'GET /api/auth/me/delete/': NO_BLOCKERS,
      'PATCH /api/auth/me/': (init) => {
        me = { ...me, ...JSON.parse(String(init.body)) }
        return { body: me }
      },
    })
    renderWithProviders(<App />, { route: '/profile' })
    expect(await screen.findByText('529.982.247-25')).toBeInTheDocument()
    expect(screen.getByText('20/05/1990')).toBeInTheDocument()
    // Name is shown, not editable.
    expect(screen.queryByLabelText('Nome completo')).not.toBeInTheDocument()

    const phone = screen.getByLabelText(/Telefone/)
    expect(phone).toHaveValue('(11) 98765-4321')
    await user.clear(phone)
    await user.type(phone, '21999998888')
    await user.type(screen.getByLabelText('Complemento'), 'Apto 52')
    await user.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    expect(await screen.findByText('Alterações salvas.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PATCH /api/auth/me/')).toMatchObject({
      phone: '21999998888',
      cep: '01310100',
      complement: 'Apto 52',
    })
  })

  it('asks for a new email and shows it as pending', async () => {
    const user = userEvent.setup()
    let me = { ...MEMBER }
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({ body: me }),
      'GET /api/auth/me/delete/': NO_BLOCKERS,
      'POST /api/auth/me/email/': () => {
        me = { ...me, pending_email: 'nova@example.com' }
        return { body: me }
      },
    })
    renderWithProviders(<App />, { route: '/profile' })
    await user.click(await screen.findByRole('button', { name: 'Alterar e-mail' }))
    await user.type(screen.getByLabelText('Novo e-mail'), 'nova@example.com')
    await user.click(screen.getByRole('button', { name: 'Enviar link' }))
    expect(await screen.findByRole('button', { name: 'Reenviar link' })).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/auth/me/email/')).toEqual({
      email: 'nova@example.com',
    })
    // The current email stays until the link is opened.
    expect(screen.getByLabelText('E-mail')).toHaveValue('maria@example.com')
  })

  it('lists what blocks the deletion', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/auth/me/delete/': {
        body: {
          grace_days: 30,
          blockers: [
            { code: 'open_loan', library: 'Central', count: 2, amount: null },
            { code: 'unpaid_fine', library: 'Central', count: 1, amount: '20.00' },
            { code: 'staff_role', library: 'Central', count: 1, amount: null, role: 'worker' },
          ],
        },
      },
    })
    renderWithProviders(<App />, { route: '/profile' })
    expect(await screen.findByText(/2 itens emprestados na Central/)).toBeInTheDocument()
    expect(screen.getByText(/Multa em aberto de R\$\s20,00 na Central/)).toBeInTheDocument()
    expect(screen.getByText(/equipe da Central \(Funcionário\)/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Excluir minha conta' })).toBeDisabled()
  })

  it('deletes the account after the password and shows the date at login', async () => {
    const user = userEvent.setup()
    let loggedIn = true
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => (loggedIn ? { body: MEMBER } : NOT_LOGGED_IN),
      'GET /api/auth/me/delete/': NO_BLOCKERS,
      'GET /api/auth/csrf/': { body: {} },
      'POST /api/auth/me/delete/': (init) => {
        if (JSON.parse(String(init.body)).password !== 'certa') {
          return { status: 400, body: { password: ['Senha incorreta.'] } }
        }
        loggedIn = false
        return { body: { deletion_date: '2027-01-10' } }
      },
    })
    renderWithProviders(<App />, { route: '/profile' })
    await user.click(await screen.findByRole('button', { name: 'Excluir minha conta' }))
    const dialog = await screen.findByRole('dialog')
    // The window itself says what happens, how to cancel and what is kept.
    expect(within(dialog).getByText(/a exclusão é cancelada/)).toBeInTheDocument()
    expect(within(dialog).getByText(/O histórico de empréstimos fica/)).toBeInTheDocument()
    const confirm = within(dialog).getByRole('button', { name: 'Excluir minha conta' })
    await user.type(within(dialog).getByLabelText('Digite sua senha para confirmar'), 'errada')
    expect(confirm).toBeDisabled() // the checkbox first
    await user.click(within(dialog).getByRole('checkbox'))
    await user.click(confirm)
    expect(await within(dialog).findByText('Senha incorreta.')).toBeInTheDocument()

    const password = within(dialog).getByLabelText('Digite sua senha para confirmar')
    await user.clear(password)
    await user.type(password, 'certa')
    await user.click(confirm)
    expect(await screen.findByText(/será excluída em 10\/01\/2027/)).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/auth/me/delete/')).toEqual({ password: 'errada' })
    await waitFor(() => expect(sessionStorage.getItem(DELETION_DATE_KEY)).toBeNull())
  })
})
