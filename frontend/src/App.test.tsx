import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from './App'
import { MARIA, NOT_LOGGED_IN, mockApi, renderWithProviders } from './test/render'

const HEALTH_OK = { body: { status: 'ok', database: 'ok' } }

describe('App routing and layout', () => {
  it('sends visitors who are not logged in to the login page', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />)

    expect(await screen.findByRole('heading', { name: 'Entrar' })).toBeInTheDocument()
  })

  it('shows the home page to a logged-in user', async () => {
    mockApi({ 'GET /api/auth/me/': { body: MARIA }, 'GET /api/health/': HEALTH_OK })
    renderWithProviders(<App />)

    expect(await screen.findByText('Olá, Maria!')).toBeInTheDocument()
    expect(await screen.findByText('Servidor e banco de dados funcionando')).toBeInTheDocument()
  })

  it('switches the interface to English', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />)
    await screen.findByRole('heading', { name: 'Entrar' })

    await userEvent.click(screen.getByText('EN'))

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
    expect(localStorage.getItem('language')).toBe('en')
  })

  it('logs out from the header', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MARIA },
      'GET /api/health/': HEALTH_OK,
      'POST /api/auth/logout/': { status: 204 },
    })
    renderWithProviders(<App />)
    await screen.findByText('Olá, Maria!')

    await userEvent.click(screen.getByRole('button', { name: 'Sair' }))

    expect(await screen.findByRole('heading', { name: 'Entrar' })).toBeInTheDocument()
  })

  it('shows a not-found page for unknown addresses', async () => {
    mockApi({ 'GET /api/auth/me/': { body: MARIA } })
    renderWithProviders(<App />, { route: '/nao-existe' })

    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
  })
})
