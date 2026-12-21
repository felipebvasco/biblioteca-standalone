import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 0 }],
}
const LIBRARY = { id: 2, name: 'Biblioteca Central', is_staff: true }
const GENRES = [{ id: 19, name: 'Ciência', is_standard: true }]

const SUMMARY = {
  id: 4,
  title: 'Superinteressante',
  publisher: 'Abril',
  cover_url: '',
  age_rating: 'L',
  age_rating_display: 'Livre',
  genres: [{ id: 19, name: 'Ciência' }],
  issues_count: 2,
  copies_total: 3,
  copies_available: 2,
  age_restricted: false,
  is_active: true,
}

const ISSUE = {
  id: 11,
  number: '482',
  year: 2026,
  month: 12,
  headline: 'O futuro da IA',
  notes: '',
  cover_url: '',
  copies_total: 2,
  copies_available: 1,
  is_active: true,
}

const MAGAZINE = {
  ...SUMMARY,
  issn: '0034-7051',
  language: 'Português',
  description: '',
  shelf_location: 'Estante 9',
  classification: '',
  issues: [ISSUE],
}

const empty = (results: unknown[]) => ({
  body: { count: results.length, next: null, previous: null, results, library: LIBRARY },
})

describe('magazines', () => {
  it('lists books and magazines separately', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/genres/': { body: GENRES },
      'GET /api/libraries/2/books/': empty([]),
      'GET /api/libraries/2/magazines/': empty([SUMMARY]),
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    expect(await screen.findByText('Esta biblioteca ainda não tem livros no acervo.')).toBeInTheDocument()
    expect(screen.queryByText('Superinteressante')).not.toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: 'Revistas' }))
    const card = await screen.findByRole('link', { name: /Superinteressante/ })
    expect(within(card).getByText('2 edições')).toBeInTheDocument()
    expect(card).toHaveAttribute('href', '/libraries/2/magazines/4')
    expect(screen.getByRole('link', { name: 'Cadastrar revista' })).toHaveAttribute(
      'href',
      '/library/2/magazines/new',
    )
  })

  it('opens on the magazines side from the link back', async () => {
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/genres/': { body: GENRES },
      'GET /api/libraries/2/magazines/': empty([SUMMARY]),
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog?type=magazines' })
    expect(await screen.findByRole('link', { name: /Superinteressante/ })).toBeInTheDocument()
  })

  it('shows issues and lets staff register a new one', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/magazines/4/': { body: MAGAZINE },
      'POST /api/libraries/2/magazines/4/issues/': {
        status: 201,
        body: { ...ISSUE, id: 12, number: '483' },
      },
    })
    renderWithProviders(<App />, { route: '/libraries/2/magazines/4' })
    expect(await screen.findByRole('heading', { name: 'Superinteressante' })).toBeInTheDocument()
    expect(screen.getByText('Nº 482')).toBeInTheDocument()
    expect(screen.getByText('dezembro de 2026')).toBeInTheDocument()
    expect(screen.getByText('O futuro da IA')).toBeInTheDocument()
    expect(screen.getByText('1 de 2 disponíveis')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Nova edição' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: /Número/ }), '483')
    await user.click(within(dialog).getByRole('button', { name: 'Cadastrar edição' }))

    expect(await screen.findByText('Edição cadastrada: Nº 483.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/magazines/4/issues/')).toMatchObject({
      number: '483',
      month: null,
      copies: 1,
      acquisition: 'purchase',
    })
  })

  it('hides staff tools and availability from a minor below the rating', async () => {
    mockApi({
      'GET /api/auth/me/': {
        body: { ...MARIA, is_minor: true, memberships: [{ library_id: 2, library_name: 'Central' }] },
      },
      'GET /api/libraries/2/magazines/4/': {
        body: { ...MAGAZINE, age_rating: '16', age_restricted: true },
      },
    })
    renderWithProviders(<App />, { route: '/libraries/2/magazines/4' })
    expect(await screen.findByText(/não está disponível para a sua idade/)).toBeInTheDocument()
    expect(screen.queryByText('1 de 2 disponíveis')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Nova edição' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Gerenciar' })).not.toBeInTheDocument()
  })
})
