import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import type { Dashboard, OverdueRow } from '../api/reports'
import { MARIA, mockApi, renderWithProviders } from '../test/render'

const MANAGER = {
  ...MARIA,
  staff_role: { role: 'manager' as const, pending_requests: 0, open_privacy_requests: 0 },
}
const OWNER = {
  ...MARIA,
  staff_role: { role: 'owner' as const, pending_requests: 0, open_privacy_requests: 0 },
}
const WORKER = {
  ...MARIA,
  staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
}

function report(overrides: Partial<Dashboard['summary']> = {}): Dashboard {
  return {
    period: {
      key: '30d',
      start: '2026-11-16',
      end: '2026-12-15',
      previous_start: '2026-10-17',
      previous_end: '2026-11-15',
      bucket: 'day',
    },
    generated_at: '2026-12-15T17:00:00-03:00',
    summary: {
      active_loans: 128,
      overdue_loans: 9,
      pickups: 412,
      pickups_previous: 368,
      pickups_change: 12,
      fine_revenue: '342.50',
      fine_revenue_previous: '302.50',
      fine_revenue_change: 13.2,
      fines_outstanding: '85.00',
      fines_waived: '20.00',
      new_members: 21,
      new_members_previous: 16,
      new_members_change: 31.3,
      ...overrides,
    },
    fine_revenue_by_method: { pix: '342.50' },
    series: {
      labels: ['2026-11-16', '2026-11-17'],
      pickups: [10, 12],
      pickups_previous: [8, 9],
      fines_counter: ['10.00', '0.00'],
      fines_online: ['0.00', '5.00'],
      new_adults: [1, 0],
      new_minors: [0, 1],
    },
    top_items: {
      all: [
        { kind: 'book', id: 7, title: 'Dom Casmurro', loans: 18 },
        {
          kind: 'issue',
          id: 3,
          title: 'Revista Piauí',
          issue: 'nº 312',
          loans: 11,
        },
      ],
      books: [{ kind: 'book', id: 7, title: 'Dom Casmurro', loans: 18 }],
      magazines: [
        {
          kind: 'issue',
          id: 3,
          title: 'Revista Piauí',
          issue: 'nº 312',
          loans: 11,
        },
      ],
    },
  }
}

function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results }
}

const OVERDUE: OverdueRow[] = [
  {
    loan_id: 41,
    member_id: 5,
    member_name: 'Carla Teste',
    card_number: '4821 0937',
    title: 'O Cortiço',
    issue: '',
    registration_number: 42,
    due_date: '2026-12-02',
    days_late: 13,
    fine_so_far: '21.67',
  },
]

describe('dashboard', () => {
  // jsdom has no layout, so recharts warns that every chart is 0×0: expected here.
  beforeEach(() => {
    vi.spyOn(console, 'warn').mockImplementation(() => {})
  })

  it('shows the numbers, rankings and overdue list, with exports for the period', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/library/dashboard/?period=30d': { body: report() },
      'GET /api/library/dashboard/?period=7d': {
        body: report({ pickups: 99 }),
      },
      'GET /api/library/dashboard/overdue/?page=1': { body: page(OVERDUE) },
    })
    renderWithProviders(<App />, { route: '/staff/dashboard' })

    expect(await screen.findByRole('heading', { name: 'Painel' })).toBeInTheDocument()
    expect(await screen.findByText('412 retiradas no período')).toBeInTheDocument()
    expect(screen.getByText('128')).toBeInTheDocument()
    expect(screen.getByText('7% dos ativos')).toBeInTheDocument()
    expect(screen.getByText('R$ 342,50')).toBeInTheDocument()
    expect(screen.getByText('+12%')).toBeInTheDocument()
    expect(
      screen.getByText(
        /^16\/11\/2026 – 15\/12\/2026 · comparado com 17\/10\/2026 – 15\/11\/2026 · números de .+, atualizados a cada 5 minutos$/,
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('Dom Casmurro')).toBeInTheDocument()
    expect(screen.getByText('Revista Piauí · nº 312')).toBeInTheDocument()
    expect(await screen.findByText('Carla Teste')).toBeInTheDocument()
    expect(screen.getByText('4821 0937')).toBeInTheDocument()
    expect(screen.getByText('13 dias')).toBeInTheDocument()
    expect(screen.getByText(/tombo 000042/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Exportar Excel' })).toHaveAttribute(
      'href',
      '/api/library/dashboard/export/?period=30d&kind=xlsx',
    )

    await user.click(screen.getByRole('radio', { name: 'Livros' }))
    expect(screen.queryByText('Revista Piauí · nº 312')).not.toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: '7 dias' }))
    expect(await screen.findByText('99 retiradas no período')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Exportar PDF' })).toHaveAttribute(
      'href',
      '/api/library/dashboard/export/?period=7d&kind=pdf',
    )
    // The overdue list (member names) is not loaded again when the period changes.
    const overdueCalls = fetchMock.mock.calls.filter(([url]) => String(url).includes('/overdue/'))
    expect(overdueCalls).toHaveLength(1)
  })

  it('a custom period applies only once both dates are typed', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/library/dashboard/?period=30d': { body: report() },
      'GET /api/library/dashboard/overdue/?page=1': { body: page([]) },
      'GET /api/library/dashboard/?period=custom&start=2026-10-01&end=2026-10-31': {
        body: report({ pickups: 50 }),
      },
    })
    renderWithProviders(<App />, { route: '/staff/dashboard' })
    await screen.findByText('412 retiradas no período')
    expect(await screen.findByText('Nenhum item atrasado.')).toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: 'Personalizado…' }))
    const apply = screen.getByRole('button', { name: 'Aplicar' })
    expect(apply).toBeDisabled()
    // "Personalizado…" picked but not applied: nothing to export yet.
    expect(screen.queryByRole('link', { name: 'Exportar PDF' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Exportar PDF' })).toBeDisabled()
    await user.type(screen.getByLabelText('De'), '01/10/2026')
    expect(apply).toBeDisabled() // one date is not enough
    await user.type(screen.getByLabelText('Até'), '31/10/2026')
    await user.click(apply)
    expect(await screen.findByText('50 retiradas no período')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Exportar PDF' })).toHaveAttribute(
      'href',
      '/api/library/dashboard/export/?period=custom&start=2026-10-01&end=2026-10-31&kind=pdf',
    )
    const custom = fetchMock.mock.calls.filter(([url]) => String(url).includes('period=custom'))
    expect(custom).toHaveLength(1)
  })

  it('a rejected custom period hides the old numbers and disables the exports', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/library/dashboard/?period=30d': { body: report() },
      'GET /api/library/dashboard/overdue/?page=1': { body: page([]) },
      'GET /api/library/dashboard/?period=custom&start=2026-10-31&end=2026-10-01': {
        status: 400,
        body: { detail: 'O início deve ser antes do fim.' },
      },
    })
    renderWithProviders(<App />, { route: '/staff/dashboard' })
    await screen.findByText('412 retiradas no período')

    await user.click(screen.getByRole('radio', { name: 'Personalizado…' }))
    await user.type(screen.getByLabelText('De'), '31/10/2026')
    await user.type(screen.getByLabelText('Até'), '01/10/2026')
    await user.click(screen.getByRole('button', { name: 'Aplicar' }))

    expect(await screen.findByText('O início deve ser antes do fim.')).toBeInTheDocument()
    expect(screen.queryByText('412 retiradas no período')).not.toBeInTheDocument()
    expect(screen.queryByText(/comparado com/)).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Exportar Excel' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Exportar Excel' })).toBeDisabled()
  })

  it('while another period loads, the old numbers are not shown', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/library/dashboard/?period=30d': {
        body: report({ active_loans: 1234 }),
      },
      'GET /api/library/dashboard/overdue/?page=1': { body: page([]) },
    })
    renderWithProviders(<App />, { route: '/staff/dashboard' })
    // Owners open it too; numbers use the language's separators.
    expect(await screen.findByText('1.234')).toBeInTheDocument()

    fetchMock.mockImplementationOnce(() => new Promise<Response>(() => {}))
    await user.click(screen.getByRole('radio', { name: 'Este ano' }))
    expect(await screen.findByLabelText('Carregando o painel')).toBeInTheDocument()
    expect(screen.queryByText('1.234')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Exportar PDF' })).toBeDisabled()
  })

  it('a failed overdue list shows an error, apart from the numbers', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/library/dashboard/?period=30d': { status: 500, body: {} },
      'GET /api/library/dashboard/overdue/?page=1': {
        status: 403,
        body: { detail: 'Você não tem permissão para executar essa ação.' },
      },
    })
    renderWithProviders(<App />, { route: '/staff/dashboard' })
    expect(
      await screen.findByText('Você não tem permissão para executar essa ação.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Atrasados agora' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Carregando os atrasados')).not.toBeInTheDocument()
  })

  it('shows the API message for an invalid period', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/library/dashboard/?period=30d': {
        status: 400,
        body: { detail: 'A data de fim não pode estar no futuro.' },
      },
      'GET /api/library/dashboard/overdue/?page=1': { body: page([]) },
    })
    renderWithProviders(<App />, { route: '/staff/dashboard' })
    expect(await screen.findByText('A data de fim não pode estar no futuro.')).toBeInTheDocument()
  })

  it('workers neither see the menu item nor open the page', async () => {
    mockApi({ 'GET /api/auth/me/': { body: WORKER } })
    renderWithProviders(<App />, { route: '/staff/dashboard' })
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Painel' })).not.toBeInTheDocument()
  })
})
