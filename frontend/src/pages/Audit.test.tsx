import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import type { AuditCategory, AuditRow } from '../api/audit'
import { MARIA, mockApi, renderWithProviders } from '../test/render'

const OWNER = {
  ...MARIA,
  staff_role: { role: 'owner' as const, pending_requests: 0, open_privacy_requests: 0 },
}
const WORKER = {
  ...MARIA,
  staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
}

const CATEGORIES: AuditCategory[] = [
  {
    value: 'fines',
    label: 'Multas',
    actions: [
      { value: 'fines.charged', label: 'Multa cobrada' },
      { value: 'fines.waived', label: 'Multa perdoada' },
    ],
  },
  { value: 'catalog', label: 'Acervo', actions: [] },
]

function row(overrides: Partial<AuditRow> = {}): AuditRow {
  return {
    id: 48211,
    created_at: '2026-12-15T17:40:51-03:00',
    actor: { id: 7, name: 'Diego Gerente', role: 'manager' },
    action: 'privacy.personal_data_viewed',
    action_label: 'Dados pessoais visualizados',
    category: 'privacy',
    target: '',
    summary: 'Painel: atrasados agora · 3 pessoas',
    details: [
      { label: 'Tela', value: 'Painel: atrasados agora' },
      { label: 'Membros', value: 'Carla Teste, Bruno Teste, Joana Lima' },
    ],
    ip: '192.168.0.12',
    browser: 'Firefox · Linux',
    ...overrides,
  }
}

function page(results: AuditRow[], count = results.length) {
  return { body: { count, next: null, previous: null, results } }
}

describe('audit log', () => {
  it('lists the library events with readable details and filters', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/library/audit/options/': { body: { categories: CATEGORIES } },
      'GET /api/library/audit/': page(
        [
          row(),
          row({
            id: 48200,
            created_at: '2026-12-14T03:30:00-03:00',
            actor: null,
            action: 'libraries.special_day_added',
            action_label: 'Dia fechado adicionado',
            target: '25/12/2026',
            summary: '25/12/2026 · feriado, fechada',
            details: [],
            ip: '',
            browser: '',
          }),
        ],
        1284,
      ),
      'GET /api/library/audit/?category=fines': page([
        row({ id: 3, action: 'fines.waived', action_label: 'Multa perdoada', summary: 'R$ 5,00' }),
      ]),
      'GET /api/library/audit/?category=fines&action=fines.waived': page([]),
    })
    renderWithProviders(<App />, { route: '/staff/audit' })

    expect(await screen.findByRole('heading', { name: 'Auditoria' })).toBeInTheDocument()
    expect(await screen.findByText('1.284 registros · mais recentes primeiro')).toBeInTheDocument()
    expect(screen.getByText('Dados pessoais visualizados')).toBeInTheDocument()
    // Date and time as recorded in São Paulo, whatever the browser's time zone.
    expect(screen.getByText('15/12/2026')).toBeInTheDocument()
    expect(screen.getByText('17:40:51')).toBeInTheDocument()
    expect(screen.getByText('Gerente')).toBeInTheDocument()
    expect(screen.getByText('192.168.0.12')).toBeInTheDocument()
    // Automatic actions have no person.
    expect(screen.getByText('Sistema')).toBeInTheDocument()
    expect(screen.getByText('Automático')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '26' })).toBeInTheDocument() // 1284 / 50 pages

    // Details open on demand.
    expect(screen.queryByText('Carla Teste, Bruno Teste, Joana Lima')).not.toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Mostrar detalhes' })[0])
    expect(screen.getByText('Carla Teste, Bruno Teste, Joana Lima')).toBeInTheDocument()
    expect(screen.getByText('Firefox · Linux')).toBeInTheDocument()
    expect(screen.getByText('48211')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Ocultar detalhes' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    // The action menu needs a category first.
    const actionSelect = screen.getByRole('combobox', { name: 'Ação' })
    expect(actionSelect).toBeDisabled()
    await user.click(screen.getByRole('combobox', { name: 'Categoria' }))
    await user.click(await screen.findByRole('option', { name: 'Multas', hidden: true }))
    expect(await screen.findByText('Multa perdoada', { selector: 'p' })).toBeInTheDocument()
    expect(screen.queryByText('Dados pessoais visualizados')).not.toBeInTheDocument()

    await user.click(screen.getByRole('combobox', { name: 'Ação' }))
    await user.click(await screen.findByRole('option', { name: 'Multa perdoada', hidden: true }))
    expect(await screen.findByText('Nenhum registro com esses filtros.')).toBeInTheDocument()

    // No export anywhere on the page.
    expect(screen.queryByRole('link', { name: /exportar/i })).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('export'))).toBe(false)
  })

  it('an end date before the start is caught by the field, without asking the API', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/library/audit/options/': { body: { categories: CATEGORIES } },
      'GET /api/library/audit/': page([row()]),
      'GET /api/library/audit/?start=2026-12-10': page([row()]),
    })
    renderWithProviders(<App />, { route: '/staff/audit' })
    await screen.findByText('Dados pessoais visualizados')
    await user.type(screen.getByLabelText('De'), '10/12/2026')
    await user.type(screen.getByLabelText('Até'), '01/12/2026')
    expect(await screen.findByText('A data não pode ser antes de 10/12/2026')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('end='))).toBe(false)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('searches a person once typing pauses, from 3 letters', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/library/audit/options/': { body: { categories: CATEGORIES } },
      'GET /api/library/audit/': page([row()], 120),
      'GET /api/library/audit/?page=2': page(
        [row({ id: 9, action_label: 'Na página 2' })],
        120,
      ),
      'GET /api/library/audit/?person=Maria': page([
        row({ id: 5, action_label: 'Feito pela Maria' }),
      ]),
    })
    renderWithProviders(<App />, { route: '/staff/audit' })
    await screen.findByText('Dados pessoais visualizados')

    // Pages: the open row closes when another page is shown.
    await user.click(screen.getAllByRole('button', { name: 'Mostrar detalhes' })[0])
    await user.click(screen.getByRole('button', { name: '2' }))
    expect(await screen.findByText('Na página 2')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Ocultar detalhes' })).not.toBeInTheDocument()

    await user.type(screen.getByLabelText('Pessoa (quem fez)'), 'Ma')
    expect(screen.getByText('Digite ao menos 3 letras.')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Pessoa (quem fez)'), 'ria')
    expect(await screen.findByText('Feito pela Maria', {}, { timeout: 2000 })).toBeInTheDocument()
    const searches = fetchMock.mock.calls.filter(([url]) => String(url).includes('person='))
    expect(searches.map(([url]) => String(url))).toEqual(['/api/library/audit/?person=Maria'])

    await user.click(screen.getByRole('button', { name: 'Limpar filtros' }))
    expect(await screen.findByText('Dados pessoais visualizados')).toBeInTheDocument()
    expect(screen.getByLabelText('Pessoa (quem fez)')).toHaveValue('')
  })

  it('actions done on the server show no person, and labels follow the language', async () => {
    mockApi({
      'GET /api/auth/me/': { body: { ...OWNER, language: 'en' } },
      'GET /api/library/audit/options/': { status: 500, body: {} },
      'GET /api/library/audit/': page([
        row({
          actor: null,
          action_label: 'Staff role given',
          ip: '',
        }),
      ]),
    })
    renderWithProviders(<App />, { route: '/staff/audit' })
    expect(await screen.findByRole('heading', { name: 'Audit log' })).toBeInTheDocument()
    expect(await screen.findByText('Staff role given')).toBeInTheDocument()
    expect(screen.getByText('Automatic')).toBeInTheDocument()
    expect(screen.getByText('1 record · newest first')).toBeInTheDocument()
    // Filter categories failed to load: said so, and the list still works.
    expect(
      screen.getByText('The filter categories could not be loaded. The list below still works.'),
    ).toBeInTheDocument()
  })

  it('the footnote says what each role sees', async () => {
    const MANAGER = {
      ...MARIA,
      staff_role: { role: 'manager' as const, pending_requests: 0, open_privacy_requests: 0 },
    }
    for (const [who, text] of [
      [OWNER, /Como dono, você vê também os eventos de conta e segurança/],
      [MANAGER, /aparecem só para o dono/],
    ] as const) {
      mockApi({
        'GET /api/auth/me/': { body: who },
        'GET /api/library/audit/options/': { body: { categories: CATEGORIES } },
        'GET /api/library/audit/': page([]),
      })
      const { unmount } = renderWithProviders(<App />, { route: '/staff/audit' })
      expect(await screen.findByText(text)).toBeInTheDocument()
      expect(screen.queryByText(/não aparecem para a biblioteca/)).not.toBeInTheDocument()
      unmount()
    }
  })

  it('workers neither see the menu item nor open the page', async () => {
    mockApi({ 'GET /api/auth/me/': { body: WORKER } })
    renderWithProviders(<App />, { route: '/staff/audit' })
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Auditoria' })).not.toBeInTheDocument()
  })
})
