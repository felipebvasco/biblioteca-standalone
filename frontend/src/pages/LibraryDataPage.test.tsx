import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { LIBRARY, mockApi, renderWithProviders, requestBody, staffUser } from '../test/render'

const REGISTRATION = {
  id: 1,
  name: 'Biblioteca Central',
  cnpj: '11222333000181',
  phone: '1133334444',
  email: 'contato@central.example',
  cep: '01310100',
  street: 'Avenida Paulista',
  number: '1000',
  complement: '',
  neighborhood: 'Bela Vista',
  city: 'São Paulo',
  state: 'SP',
  created_at: '2026-12-01T10:00:00-03:00',
}

describe('library data (owners)', () => {
  it('shows the registration formatted and saves a change, refreshing the header', async () => {
    const user = userEvent.setup()
    let renamed = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: staffUser('owner') },
      'GET /api/library/': () => ({
        body: renamed
          ? {
              ...LIBRARY,
              name: 'Biblioteca Municipal',
              branding: { ...LIBRARY.branding, name: 'Biblioteca Municipal' },
            }
          : LIBRARY,
      }),
      'GET /api/library/registration/': { body: REGISTRATION },
      'PATCH /api/library/registration/': () => {
        renamed = true
        return { body: { ...REGISTRATION, name: 'Biblioteca Municipal' } }
      },
    })
    renderWithProviders(<App />, { route: '/staff/library-data' })

    expect(await screen.findByRole('heading', { name: 'Dados da biblioteca' })).toBeInTheDocument()
    expect(await screen.findByDisplayValue('11.222.333/0001-81')).toBeInTheDocument()
    expect(screen.getByDisplayValue('(11) 3333-4444')).toBeInTheDocument()
    const save = screen.getByRole('button', { name: 'Salvar' })
    expect(save).toBeDisabled()

    const name = screen.getByRole('textbox', { name: /Nome da biblioteca/ })
    await user.clear(name)
    await user.type(name, 'Biblioteca Municipal')
    await user.click(save)

    expect(await screen.findByText('Dados da biblioteca salvos.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PATCH /api/library/registration/')).toMatchObject({
      name: 'Biblioteca Municipal',
      cnpj: '11222333000181',
      phone: '1133334444',
      cep: '01310100',
    })
    // The library's public data is loaded again (header, emails...).
    expect(
      fetchMock.mock.calls.filter(([url]) => String(url) === '/api/library/').length,
    ).toBeGreaterThan(1)
  })

  it('shows the field errors from the server', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: staffUser('owner') },
      'GET /api/library/registration/': { body: REGISTRATION },
      'PATCH /api/library/registration/': { status: 400, body: { cnpj: ['CNPJ inválido.'] } },
    })
    renderWithProviders(<App />, { route: '/staff/library-data' })
    const email = await screen.findByRole('textbox', { name: /E-mail de contato/ })
    await user.clear(email)
    await user.type(email, 'novo@central.example')
    await user.click(screen.getByRole('button', { name: 'Salvar' }))
    expect(await screen.findByText('CNPJ inválido.')).toBeInTheDocument()
  })

  it('managers cannot open it', async () => {
    mockApi({ 'GET /api/auth/me/': { body: staffUser('manager') } })
    renderWithProviders(<App />, { route: '/staff/library-data' })
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
  })
})

describe('the library look on public pages', () => {
  it('the login page shows the library name and colors', async () => {
    mockApi({
      'GET /api/auth/me/': { status: 403, body: {} },
      'GET /api/library/': {
        body: {
          ...LIBRARY,
          membership: { status: 'anonymous', rejection_reason: null },
          branding: {
            name: 'Central de Campinas',
            primary_color: '#2F5D8A',
            palette: { shades: Array(10).fill('#2F5D8A'), light: 6, dark: 4, adjusted: false },
            logo_url: null,
          },
        },
      },
    })
    const { container } = renderWithProviders(<App />, { route: '/login' })
    expect(await screen.findByRole('link', { name: 'Central de Campinas' })).toBeInTheDocument()
    expect(container.ownerDocument.querySelector('style[data-library-brand]')).not.toBeNull()
    // The software is still named at the bottom.
    expect(screen.getAllByText('Hub dos Livros').length).toBeGreaterThan(0)
  })
})
