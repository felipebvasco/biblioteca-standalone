import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const MANAGER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'manager', pending_requests: 0 }],
}
const MEMBER = { ...MARIA, memberships: [{ library_id: 2, library_name: 'Central' }] }
const RULES = {
  loan_days: 7,
  renewals_allowed: 1,
  max_active: 5,
  pickup_days: 1,
  max_reservations: 3,
  default_replacement_value: '50.00',
  fine_days: 30,
}
const LANCAMENTO = {
  id: 1,
  name: 'Lançamento',
  local_only: false,
  loan_days: 3,
  renewals_allowed: 0,
  fine_days: 10,
  items: 12,
}
const RARA = {
  id: 2,
  name: 'Obra rara',
  local_only: true,
  loan_days: null,
  renewals_allowed: null,
  fine_days: null,
  items: 4,
}
const GENERAL_RULE = { local_only: false, loan_days: null, renewals_allowed: null }
const BOOK = {
  id: 7,
  title: 'O Cortiço',
  subtitle: '',
  authors: 'Aluísio Azevedo',
  year: 1890,
  cover_url: '',
  age_rating: 'L',
  age_rating_display: 'Livre',
  genres: [],
  copies_total: 3,
  copies_available: 2,
  age_restricted: false,
  loan_rule: GENERAL_RULE,
  is_active: true,
}

function page(results: unknown[]) {
  return {
    body: {
      count: results.length,
      next: null,
      previous: null,
      results,
      library: { id: 2, name: 'Biblioteca Central', is_staff: false },
    },
  }
}

describe('loan rule profiles', () => {
  it('managers see the profiles and create one with a custom loan length', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/libraries/2/loan-settings/': { body: RULES },
      'GET /api/libraries/2/loan-profiles/': { body: [LANCAMENTO, RARA] },
      'GET /api/libraries/2/schedule/': { body: { weekly: [], status: {}, upcoming: [], can_edit: true } },
      'POST /api/libraries/2/loan-profiles/': {
        status: 201,
        body: { ...LANCAMENTO, id: 3, name: 'Infantil', loan_days: 14, items: 0 },
      },
    })
    renderWithProviders(<App />, { route: '/library/2/settings' })
    expect(
      await screen.findByText('empréstimo de 3 dias · sem renovação · multa em 10 dias'),
    ).toBeInTheDocument()
    expect(screen.getByText('Só consulta local')).toBeInTheDocument()
    expect(screen.getByText('12 itens')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '+ Novo perfil' }))
    await user.type(screen.getByRole('textbox', { name: /Nome do perfil/ }), 'Infantil')
    const loanLength = screen.getByRole('radiogroup', { name: 'Prazo do empréstimo' })
    expect(within(loanLength).getByText('Igual à regra geral (7 dias)')).toBeInTheDocument()
    await user.click(within(loanLength).getByText('Personalizado'))
    const days = screen.getByRole('textbox', { name: 'Prazo do empréstimo' })
    await user.clear(days)
    await user.type(days, '14')
    await user.click(screen.getByRole('button', { name: 'Salvar perfil' }))
    expect(await screen.findByText('Perfil "Infantil" salvo.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/loan-profiles/')).toEqual({
      name: 'Infantil',
      local_only: false,
      loan_days: 14,
      renewals_allowed: null,
      fine_days: null,
    })
  })

  it('refuses an out-of-range loan length instead of changing it silently', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/libraries/2/loan-settings/': { body: RULES },
      'GET /api/libraries/2/loan-profiles/': { body: [] },
      'GET /api/libraries/2/schedule/': { body: { weekly: [], status: {}, upcoming: [], can_edit: true } },
    })
    renderWithProviders(<App />, { route: '/library/2/settings' })
    const days = await screen.findByRole('textbox', { name: /Prazo do empréstimo/ })
    await user.clear(days)
    await user.type(days, '0')
    await user.tab()
    expect(days).toHaveValue('0')
    await user.click(screen.getAllByRole('button', { name: 'Salvar alterações' })[0])
    expect(await screen.findByText('Entre 1 e 90')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PATCH')).toBe(false)
  })

  it('members see reading-only items and rules that differ in the catalog', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/libraries/2/books/': page([
        { ...BOOK, loan_rule: { local_only: false, loan_days: 3, renewals_allowed: 0 } },
        { ...BOOK, id: 8, title: 'Atlas do Império', loan_rule: { ...GENERAL_RULE, local_only: true } },
        { ...BOOK, id: 9, title: 'Memórias Póstumas' },
      ]),
      'GET /api/libraries/2/genres/': { body: [] },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    const launch = await screen.findByRole('link', { name: /O Cortiço/ })
    expect(within(launch).getByText('Empréstimo de 3 dias · sem renovação')).toBeInTheDocument()
    const rare = screen.getByRole('link', { name: /Atlas do Império/ })
    expect(within(rare).getByText('Consulta local')).toBeInTheDocument()
    expect(within(rare).getByText('Leia na biblioteca')).toBeInTheDocument()
    const plain = screen.getByRole('link', { name: /Memórias Póstumas/ })
    expect(within(plain).queryByText(/Empréstimo de/)).not.toBeInTheDocument()
  })

  it('staff move a book to a reading-only profile and are told what gets cancelled', async () => {
    const user = userEvent.setup()
    const detail = {
      ...BOOK,
      isbn: '',
      publisher: '',
      edition: '',
      pages: null,
      language: '',
      synopsis: '',
      shelf_location: '',
      classification: '',
      replacement_value: null,
      rule_profile: null,
      local_only_impact: { requests: 2, lines: 3 },
      my_loan: null,
      my_reservation: null,
      queue_length: 3,
    }
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/libraries/2/books/7/': { body: detail },
      'GET /api/libraries/2/genres/': { body: [] },
      'GET /api/libraries/2/loan-settings/': { body: RULES },
      'GET /api/libraries/2/loan-profiles/': { body: [LANCAMENTO, RARA] },
      'GET /api/libraries/2/schedule/': { body: { weekly: [], status: {}, upcoming: [], can_edit: true } },
      'PATCH /api/libraries/2/books/7/': { body: { ...detail, rule_profile: 2 } },
      'GET /api/libraries/2/books/7/copies/': { body: [] },
    })
    renderWithProviders(<App />, { route: '/library/2/catalog/7/edit' })
    expect(
      await screen.findByText(/Empréstimo de 7 dias · 1 renovação · multa chega ao valor/),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'Lançamento' }))
    expect(screen.getByText(/Empréstimo de 3 dias · sem renovação/)).toBeInTheDocument()
    expect(screen.queryByText(/serão cancelados/)).not.toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: 'Obra rara' }))
    expect(
      screen.getByText(/2 pedidos de retirada e 3 pessoas na fila serão cancelados/),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Salvar alterações' }))
    expect(await screen.findByRole('heading', { name: 'O Cortiço' })).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PATCH /api/libraries/2/books/7/')).toMatchObject({
      rule_profile: 2,
    })
  })
})
