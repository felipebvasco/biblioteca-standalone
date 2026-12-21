import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, privacyInfo, renderWithProviders, requestBody } from '../test/render'
import { daysUntil, dueLevel } from '../utils/dates'

function isoIn(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

const MEMBER = { ...MARIA, memberships: [{ library_id: 2, library_name: 'Central' }] }
const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 0 }],
}
const RULES = {
  loan_days: 7,
  renewals_allowed: 1,
  max_active: 5,
  pickup_days: 1,
  max_reservations: 3,
  default_replacement_value: '50.00',
}

const BOOK = {
  id: 7,
  title: 'Dom Casmurro',
  subtitle: '',
  authors: 'Machado de Assis',
  year: 1899,
  cover_url: '',
  age_rating: 'L',
  age_rating_display: 'Livre',
  genres: [],
  copies_total: 2,
  copies_available: 2,
  age_restricted: false,
  is_active: true,
  isbn: '',
  publisher: '',
  edition: '',
  pages: null,
  language: '',
  synopsis: '',
  shelf_location: '',
  classification: '',
  my_loan: null,
}

function loan(extra: Record<string, unknown> = {}) {
  return {
    id: 30,
    status: 'active',
    status_display: 'Emprestado',
    library: { id: 2, name: 'Central' },
    item: { kind: 'book', id: 7, title: 'Dom Casmurro', detail: 'Machado de Assis', cover_url: '' },
    registration_number: 1,
    requested_at: '2026-12-01T10:00:00-03:00',
    hold_until: isoIn(1),
    picked_up_at: '2026-12-01T11:00:00-03:00',
    due_date: isoIn(1),
    renewals: 0,
    renewals_left: 1,
    can_renew: true,
    returned_at: null,
    closed_at: null,
    ...extra,
  }
}

describe('countdown levels', () => {
  it('goes sage, honey, brick', () => {
    expect(daysUntil(isoIn(5))).toBe(5)
    expect(dueLevel(5)).toBe('ok')
    expect(dueLevel(2)).toBe('soon')
    expect(dueLevel(1)).toBe('soon')
    expect(dueLevel(0)).toBe('urgent')
    expect(dueLevel(-3)).toBe('urgent')
  })
})

describe('loans', () => {
  it('a member requests a book from its page', async () => {
    const user = userEvent.setup()
    let requested = false
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/libraries/2/books/7/': () => ({
        body: requested
          ? {
              ...BOOK,
              copies_available: 1,
              my_loan: { id: 30, status: 'requested', hold_until: isoIn(1), due_date: null },
            }
          : BOOK,
      }),
      'GET /api/libraries/2/loan-settings/': { body: RULES },
      'POST /api/libraries/2/books/7/loan/': () => {
        requested = true
        return { status: 201, body: loan({ status: 'requested', due_date: null }) }
      },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog/7' })
    await user.click(await screen.findByRole('button', { name: 'Pedir empréstimo' }))
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText(/O empréstimo dura 7 dias/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Pedir' }))
    expect(await screen.findByText(/Pedido feito! Retire no balcão/)).toBeInTheDocument()
    expect(await screen.findByText('Você pediu este item.')).toBeInTheDocument()
    expect(screen.getByText('Retire até amanhã')).toBeInTheDocument()
  })

  it('the book page says which loan rule applies', async () => {
    let rule: unknown = { local_only: false, loan_days: 3, renewals_allowed: 0 }
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/libraries/2/books/7/': () => ({ body: { ...BOOK, loan_rule: rule } }),
    })
    const { unmount } = renderWithProviders(<App />, { route: '/libraries/2/catalog/7' })
    const row = (await screen.findByText('Regra de empréstimo')).closest('tr')!
    expect(row).toHaveTextContent('Empréstimo de 3 dias · sem renovação')
    unmount()

    rule = null // same as the library's general rule
    renderWithProviders(<App />, { route: '/libraries/2/catalog/7' })
    expect((await screen.findByText('Regra de empréstimo')).closest('tr')).toHaveTextContent(
      'Regra geral',
    )
  })

  it('non-members can become members from the book page', async () => {
    const user = userEvent.setup()
    let joined = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({ body: joined ? MEMBER : MARIA }),
      'GET /api/libraries/2/books/7/': { body: BOOK },
      'GET /api/libraries/2/membership/': {
        body: {
          id: 2,
          name: 'Central',
          city: 'São Paulo',
          state: 'SP',
          is_member: false,
          request_status: null,
          rejection_reason: null,
        },
      },
      'GET /api/libraries/2/privacy/': privacyInfo(2),
      'POST /api/libraries/2/join/': () => {
        joined = true
        return { status: 204 }
      },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog/7' })
    expect(await screen.findByText(/Entre nesta biblioteca/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pedir empréstimo' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Tornar-se membro' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Entrar em Central?')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Tornar-se membro' }))
    expect(await screen.findByText('Você agora é membro de Central.')).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Pedir empréstimo' })).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/libraries/2/join/')).toBe(
      true,
    )
  })

  it('my loans shows the countdown and renews', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/fines/': { body: [] },
      'GET /api/reservations/': { body: [] },
      'GET /api/loans/': { body: [loan()] },
      'POST /api/loans/30/renew/': { body: loan({ due_date: isoIn(8), renewals_left: 0 }) },
    })
    renderWithProviders(<App />, { route: '/loans' })
    const strip = await screen.findByText('Vence amanhã')
    expect(strip.closest('[data-level]')).toHaveAttribute('data-level', 'soon')
    expect(screen.getByText('Você ainda pode renovar 1 vez pelo app.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Renovar' }))
    await user.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: 'Renovar' }),
    )
    expect(await screen.findByText(/Renovado! Devolva até/)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url) === '/api/loans/30/renew/')).toBe(true)
  })

  it('overdue loans are urgent and cannot be renewed', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/fines/': { body: [] },
      'GET /api/reservations/': { body: [] },
      'GET /api/loans/': { body: [loan({ due_date: isoIn(-2), can_renew: false })] },
    })
    renderWithProviders(<App />, { route: '/loans' })
    const strip = await screen.findByText('Atrasado há 2 dias')
    expect(strip.closest('[data-level]')).toHaveAttribute('data-level', 'urgent')
    expect(screen.getByText(/O prazo já passou/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Renovar' })).not.toBeInTheDocument()
  })

  it('with two libraries, loans come in one block per library and can be filtered', async () => {
    const user = userEvent.setup()
    const bairro = { id: 4, name: 'Bairro' }
    mockApi({
      'GET /api/auth/me/': {
        body: {
          ...MEMBER,
          memberships: [...MEMBER.memberships, { library_id: 4, library_name: 'Bairro' }],
        },
      },
      'GET /api/fines/': { body: [] },
      'GET /api/reservations/': { body: [] },
      'GET /api/loans/': {
        body: [
          loan(),
          loan({
            id: 31,
            library: bairro,
            status: 'requested',
            due_date: null,
            item: { kind: 'book', id: 9, title: 'Vidas Secas', detail: '', cover_url: '' },
          }),
        ],
      },
      'GET /api/loans/?scope=history': { body: [] },
    })
    renderWithProviders(<App />, { route: '/loans' })
    const central = await screen.findByRole('region', { name: 'Central' })
    expect(within(central).getByText('Dom Casmurro')).toBeInTheDocument()
    expect(within(central).getByText('1 emprestado')).toBeInTheDocument()
    const other = screen.getByRole('region', { name: 'Bairro' })
    expect(within(other).getByText('Vidas Secas')).toBeInTheDocument()
    expect(within(other).getByText('1 aguardando retirada')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Bairro/ }))
    expect(screen.queryByRole('region', { name: 'Central' })).not.toBeInTheDocument()
    expect(screen.getByText('Vidas Secas')).toBeInTheDocument()
    // The filter stays when switching tabs.
    await user.click(screen.getByText('Histórico'))
    expect(await screen.findByText('Nada por aqui ainda.')).toBeInTheDocument()
    await user.click(screen.getByText('Atuais'))
    expect(await screen.findByRole('button', { name: /^Bairro/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('staff confirm a pickup starting from the last condition', async () => {
    const user = userEvent.setup()
    const pending = loan({
      status: 'requested',
      due_date: null,
      member: { id: 5, full_name: 'Carla Teste', cpf: '01311054693' },
      condition: 'damaged',
    })
    let picked = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/circulation/': () => ({
        body: { pickups: picked ? [] : [pending], overdue: [] },
      }),
      'POST /api/libraries/2/loans/30/pickup/': () => {
        picked = true
        return { body: { ...pending, status: 'active', due_date: isoIn(7) } }
      },
    })
    renderWithProviders(<App />, { route: '/library/2/circulation' })
    await user.click(await screen.findByRole('button', { name: 'Confirmar retirada' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('combobox', { name: /Estado do exemplar/ })).toHaveValue(
      'Danificado',
    )
    await user.type(within(dialog).getByRole('textbox', { name: 'Observações' }), 'capa solta')
    await user.click(within(dialog).getByRole('button', { name: 'Confirmar retirada' }))
    expect(await screen.findByText('Entregue para Carla Teste.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/loans/30/pickup/')).toEqual({
      condition: 'damaged',
      notes: 'capa solta',
    })
    expect(await screen.findByText('Nenhum pedido aguardando.')).toBeInTheDocument()
  })

  it('managers change the loan rules', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': {
        body: {
          ...MARIA,
          staff_roles: [
            { library_id: 2, library_name: 'Central', role: 'manager', pending_requests: 0 },
          ],
        },
      },
      'GET /api/libraries/2/loan-settings/': { body: RULES },
      'PATCH /api/libraries/2/loan-settings/': { body: { ...RULES, loan_days: 14 } },
    })
    renderWithProviders(<App />, { route: '/library/2/settings' })
    const days = await screen.findByRole('textbox', { name: /Prazo do empréstimo/ })
    // Money in the Brazilian format, as everywhere else.
    const money = screen.getByRole('textbox', { name: /Valor de reposição padrão/ })
    expect(money).toHaveValue('R$ 50,00')
    await user.clear(money)
    await user.type(money, '60')
    await user.tab()
    expect(money).toHaveValue('R$ 60,00')
    await user.clear(days)
    await user.type(days, '14')
    await user.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    expect(await screen.findByText(/Configurações salvas/)).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PATCH /api/libraries/2/loan-settings/')).toMatchObject({
      loan_days: 14,
    })
  })
  it('the loans page lists everything out, filters, and registers a return', async () => {
    const user = userEvent.setup()
    const member = { id: 5, full_name: 'Carla Teste', cpf: '01311054693' }
    const late = loan({ id: 41, due_date: isoIn(-3), member, condition: 'good' })
    const waiting = loan({
      id: 42,
      status: 'requested',
      due_date: null,
      registration_number: 2,
      member: { id: 6, full_name: 'Bruno Teste', cpf: '35852250473' },
      condition: 'good',
    })
    const counts = { all: 2, active: 1, requested: 1, soon: 0, overdue: 1 }
    let returned = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/loans/': () => ({
        body: {
          count: returned ? 1 : 2,
          next: null,
          previous: null,
          results: returned ? [waiting] : [late, waiting],
          counts: returned ? { ...counts, all: 1, active: 0, overdue: 0 } : counts,
        },
      }),
      'GET /api/libraries/2/loans/?status=overdue': {
        body: { count: 1, next: null, previous: null, results: [late], counts },
      },
      'POST /api/libraries/2/loans/41/return/': () => {
        returned = true
        return { body: { ...late, status: 'returned' } }
      },
    })
    renderWithProviders(<App />, { route: '/library/2/loans' })
    expect(await screen.findByText('1 atrasado')).toBeInTheDocument()
    expect(screen.getByText('Atrasado há 3 dias')).toBeInTheDocument()
    expect(screen.getByText('Bruno Teste')).toBeInTheDocument()

    expect(screen.getByRole('link', { name: 'Exportar CSV' })).toHaveAttribute(
      'href',
      '/api/libraries/2/loans/export/?kind=csv',
    )
    await user.click(screen.getByRole('radio', { name: 'Atrasados (1)' }))
    await screen.findByText('Atrasado há 3 dias')
    expect(screen.queryByText('Bruno Teste')).not.toBeInTheDocument()
    // Exports follow the filter on screen.
    expect(screen.getByRole('link', { name: 'Exportar PDF' })).toHaveAttribute(
      'href',
      '/api/libraries/2/loans/export/?kind=pdf&status=overdue',
    )

    await user.click(screen.getByRole('radio', { name: 'Todos (2)' }))
    await user.click(await screen.findByRole('button', { name: 'Registrar devolução' }))
    const dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Registrar devolução' }))
    expect(await screen.findByText('Devolução de Carla Teste registrada.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/loans/41/return/')).toEqual({
      condition: 'good',
      notes: '',
      charge: null,
    })
    expect(await screen.findByText('Nenhum emprestado')).toBeInTheDocument()
  })
})
