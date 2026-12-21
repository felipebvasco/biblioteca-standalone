import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, privacyInfo, renderWithProviders, requestBody } from '../test/render'

const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 0 }],
}
const MINOR = {
  ...MARIA,
  birth_date: '2010-03-15',
  is_minor: true,
  memberships: [{ library_id: 2, library_name: 'Central' }],
}

const GENRES = [
  { id: 3, name: 'Policial', is_standard: true },
  { id: 5, name: 'Terror', is_standard: true },
]

const BOOK = {
  id: 7,
  title: 'O Cemitério',
  subtitle: '',
  authors: 'Stephen King',
  year: 2013,
  cover_url: '',
  age_rating: '18',
  age_rating_display: '18+',
  genres: [{ id: 5, name: 'Terror' }],
  copies_total: 2,
  copies_available: 1,
  age_restricted: false,
  is_active: true,
}

function page(results: unknown[], isStaff = false) {
  return {
    body: {
      count: results.length,
      next: null,
      previous: null,
      results,
      library: { id: 2, name: 'Biblioteca Central', is_staff: isStaff },
    },
  }
}

describe('catalog', () => {
  it('members of two libraries switch library or see all, one block per library', async () => {
    const user = userEvent.setup()
    const both = {
      ...MARIA,
      memberships: [
        { library_id: 2, library_name: 'Biblioteca Central' },
        { library_id: 4, library_name: 'Biblioteca do Bairro' },
      ],
    }
    const rule = { local_only: false, loan_days: null, renewals_allowed: null }
    const central = page([{ ...BOOK, loan_rule: rule }])
    const bairro = {
      body: {
        ...page([]).body,
        count: 1,
        results: [{ ...BOOK, id: 30, title: 'Vidas Secas', loan_rule: rule }],
        library: { id: 4, name: 'Biblioteca do Bairro', is_staff: false },
      },
    }
    mockApi({
      'GET /api/auth/me/': { body: both },
      'GET /api/libraries/2/books/': central,
      'GET /api/libraries/4/books/': bairro,
      'GET /api/libraries/2/genres/': { body: GENRES },
      'GET /api/libraries/4/genres/': { body: GENRES },
      'GET /api/blocks/': { body: [] },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    expect(await screen.findByRole('link', { name: /O Cemitério/ })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Vidas Secas/ })).not.toBeInTheDocument()

    await user.click(await screen.findByRole('button', { name: /^Todas/ }))
    const other = await screen.findByRole('region', { name: 'Biblioteca do Bairro' })
    expect(within(other).getByRole('link', { name: /Vidas Secas/ })).toHaveAttribute(
      'href',
      '/libraries/4/catalog/30',
    )
    expect(screen.getByRole('region', { name: 'Biblioteca Central' })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^Biblioteca do Bairro/ }))
    expect(await screen.findByRole('link', { name: /Vidas Secas/ })).toBeInTheDocument()
    expect(screen.queryByRole('region')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Biblioteca do Bairro/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
  })

  it('lists books with availability and lets staff register new ones', async () => {
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/books/': page([BOOK], true),
      'GET /api/libraries/2/genres/': { body: GENRES },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    const card = await screen.findByRole('link', { name: /O Cemitério/ })
    expect(within(card).getByText('1 de 2 disponíveis')).toBeInTheDocument()
    expect(screen.getByText('Biblioteca Central')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Cadastrar livro' })).toHaveAttribute(
      'href',
      '/library/2/catalog/new',
    )
  })

  it('marks books above a minor’s age and hides staff tools', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MINOR },
      'GET /api/libraries/2/books/': page([{ ...BOOK, age_restricted: true }]),
      'GET /api/libraries/2/genres/': { body: GENRES },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    expect(await screen.findByText('Não disponível para a sua idade')).toBeInTheDocument()
    expect(screen.queryByText('1 de 2 disponíveis')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Cadastrar livro' })).not.toBeInTheDocument()
  })

  it('visitors see a banner to become members; minors send a request', async () => {
    const user = userEvent.setup()
    let requested = false
    const status = {
      id: 2,
      name: 'Biblioteca Central',
      city: 'São Paulo',
      state: 'SP',
      is_member: false,
      request_status: null as string | null,
      rejection_reason: null,
    }
    mockApi({
      'GET /api/auth/me/': { body: { ...MINOR, memberships: [] } },
      'GET /api/libraries/2/books/': page([BOOK]),
      'GET /api/libraries/2/genres/': { body: GENRES },
      'GET /api/libraries/2/membership/': () => ({
        body: { ...status, request_status: requested ? 'pending' : null },
      }),
      'GET /api/libraries/2/privacy/': privacyInfo(2),
      'POST /api/libraries/2/join/': () => {
        requested = true
        return { status: 202, body: { status: 'pending', detail: 'Pedido enviado.' } }
      },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    expect(await screen.findByText('Você não é membro de Biblioteca Central')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Pedir para entrar' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/vá até lá com seu responsável legal/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Pedir para entrar' }))
    expect(await screen.findByText('Pedido enviado.')).toBeInTheDocument()
    expect(await screen.findByText('Aguardando aprovação')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pedir para entrar' })).not.toBeInTheDocument()
  })

  it('members and staff see no banner', async () => {
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/books/': page([BOOK], true),
      'GET /api/libraries/2/genres/': { body: GENRES },
    })
    renderWithProviders(<App />, { route: '/libraries/2/catalog' })
    await screen.findByRole('link', { name: /O Cemitério/ })
    expect(screen.queryByText(/Você não é membro/)).not.toBeInTheDocument()
  })

  it('fills the form from the ISBN lookup and requires the age rating', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/genres/': { body: GENRES },
      'GET /api/libraries/2/catalog/isbn/8581050395/': {
        body: {
          isbn: '9788581050393',
          found: true,
          existing_book_id: null,
          title: 'O Cemitério',
          authors: 'Stephen King',
          publisher: 'Suma',
          year: 2013,
          sources: {
            title: 'BrasilAPI',
            authors: 'BrasilAPI',
            publisher: 'BrasilAPI',
            year: 'BrasilAPI',
          },
          cover_token: 'tok',
          suggested_genre_ids: [5],
          age_rating_hint: '18',
        },
      },
      'POST /api/libraries/2/books/': { status: 201, body: { ...BOOK, id: 9 } },
      'GET /api/libraries/2/books/9/': {
        body: {
          ...BOOK,
          id: 9,
          isbn: '9788581050393',
          publisher: 'Suma',
          edition: '',
          pages: null,
          language: '',
          synopsis: '',
          shelf_location: '',
          classification: '',
          replacement_value: null,
          default_replacement_value: '50.00',
        },
      },
      'GET /api/libraries/2/books/9/copies/': { body: [] },
    })
    renderWithProviders(<App />, { route: '/library/2/catalog/new' })

    await user.type(await screen.findByRole('textbox', { name: 'ISBN' }), '8581050395')
    await user.click(screen.getByRole('button', { name: 'Buscar' }))

    expect(await screen.findByDisplayValue('O Cemitério')).toBeInTheDocument()
    expect(screen.getByText(/Dados de: BrasilAPI/)).toBeInTheDocument()
    expect(screen.getByText(/considere 18 anos/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Cadastrar livro' }))
    expect(await screen.findByText('Escolha a classificação indicativa')).toBeInTheDocument()

    await user.click(screen.getByRole('combobox', { name: /Classificação indicativa/ }))
    await user.click(await screen.findByText('Não recomendado para menores de 18 anos'))
    await user.click(screen.getByRole('button', { name: 'Cadastrar livro' }))

    expect(await screen.findByRole('heading', { name: 'O Cemitério' })).toBeInTheDocument()
    // No value of its own: the library's default, marked as such.
    expect(screen.getByText(/R\$\s50,00 \(padrão da biblioteca\)/)).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/books/')).toMatchObject({
      isbn: '9788581050393',
      title: 'O Cemitério',
      age_rating: '18',
      genres: [5],
      cover_token: 'tok',
      copies: 1,
    })
  }, 20000)
})
