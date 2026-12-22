import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody, staffUser } from '../test/render'

const WORKER = {
  ...MARIA,
  staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
}
const MINOR = {
  ...MARIA,
  birth_date: '2010-03-15',
  is_minor: true,
  membership: { status: 'member' as const, rejection_reason: null },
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
  it('lists books with availability and lets staff register new ones', async () => {
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/library/books/': page([BOOK], true),
      'GET /api/library/genres/': { body: GENRES },
    })
    renderWithProviders(<App />, { route: '/catalog' })
    const card = await screen.findByRole('link', { name: /O Cemitério/ })
    expect(within(card).getByText('1 de 2 disponíveis')).toBeInTheDocument()
    // The page names the library (the header does too).
    expect(within(screen.getByRole('main')).getByText('Biblioteca Central')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Cadastrar livro' })).toHaveAttribute(
      'href',
      '/staff/catalog/new',
    )
  })

  it('marks books above a minor’s age and hides staff tools', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MINOR },
      'GET /api/library/books/': page([{ ...BOOK, age_restricted: true }]),
      'GET /api/library/genres/': { body: GENRES },
    })
    renderWithProviders(<App />, { route: '/catalog' })
    expect(await screen.findByText('Não disponível para a sua idade')).toBeInTheDocument()
    expect(screen.queryByText('1 de 2 disponíveis')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Cadastrar livro' })).not.toBeInTheDocument()
  })

  it('a minor whose request was refused sees why and can ask again', async () => {
    const user = userEvent.setup()
    let requested = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({
        body: {
          ...MINOR,
          membership: requested
            ? { status: 'pending', rejection_reason: null }
            : { status: 'rejected', rejection_reason: 'Responsável não compareceu.' },
        },
      }),
      'GET /api/library/books/': page([BOOK]),
      'GET /api/library/genres/': { body: GENRES },
      'POST /api/library/membership/': () => {
        requested = true
        return { status: 202, body: { status: 'pending', detail: 'Pedido enviado.' } }
      },
    })
    renderWithProviders(<App />, { route: '/catalog' })
    expect(await screen.findByText('Você não é membro de Biblioteca Central')).toBeInTheDocument()
    expect(screen.getByText('Pedido recusado: Responsável não compareceu.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Pedir novamente' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/vá até lá com seu responsável legal/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Pedir novamente' }))
    expect(await screen.findByText('Pedido enviado.')).toBeInTheDocument()
    expect(await screen.findByText('Aguardando aprovação')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pedir novamente' })).not.toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/library/membership/', expect.anything())
  })

  it('staff who are not members can become members at once', async () => {
    const user = userEvent.setup()
    let member = false
    mockApi({
      'GET /api/auth/me/': () => ({
        body: staffUser('worker', { member }),
      }),
      'GET /api/library/books/': page([BOOK], true),
      'GET /api/library/genres/': { body: GENRES },
      'POST /api/library/membership/': () => {
        member = true
        return { status: 204 }
      },
    })
    renderWithProviders(<App />, { route: '/catalog' })
    await user.click(await screen.findByRole('button', { name: 'Tornar-se membro' }))
    const dialog = await screen.findByRole('dialog')
    expect(
      within(dialog).getByText('Você poderá pedir empréstimos logo em seguida.'),
    ).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Tornar-se membro' }))
    expect(
      await screen.findByText('Você agora é membro de Biblioteca Central.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Você não é membro/)).not.toBeInTheDocument()
  })

  it('members and staff see no banner', async () => {
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/library/books/': page([BOOK], true),
      'GET /api/library/genres/': { body: GENRES },
    })
    renderWithProviders(<App />, { route: '/catalog' })
    await screen.findByRole('link', { name: /O Cemitério/ })
    expect(screen.queryByText(/Você não é membro/)).not.toBeInTheDocument()
  })

  it('fills the form from the ISBN lookup and requires the age rating', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/library/genres/': { body: GENRES },
      'GET /api/library/catalog/isbn/8581050395/': {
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
      'POST /api/library/books/': { status: 201, body: { ...BOOK, id: 9 } },
      'GET /api/library/books/9/': {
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
      'GET /api/library/books/9/copies/': { body: [] },
    })
    renderWithProviders(<App />, { route: '/staff/catalog/new' })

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
    expect(requestBody(fetchMock, 'POST /api/library/books/')).toMatchObject({
      isbn: '9788581050393',
      title: 'O Cemitério',
      age_rating: '18',
      genres: [5],
      cover_token: 'tok',
      copies: 1,
    })
  }, 20000)
})
