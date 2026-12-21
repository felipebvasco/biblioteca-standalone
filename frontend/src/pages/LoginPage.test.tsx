import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import i18n from '../i18n'
import { MARIA, NOT_LOGGED_IN, mockApi, renderWithProviders, requestBody } from '../test/render'

async function fillAndSubmit(cpf: string, password: string) {
  await userEvent.type(await screen.findByLabelText('CPF'), cpf)
  await userEvent.type(screen.getByLabelText('Senha'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
}

describe('LoginPage', () => {
  it('formats the CPF while typing', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />, { route: '/login' })

    const cpf = await screen.findByLabelText('CPF')
    await userEvent.type(cpf, '52998224725')

    expect(cpf).toHaveValue('529.982.247-25')
  })

  it('validates the CPF before calling the API', async () => {
    const fetchMock = mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />, { route: '/login' })

    await fillAndSubmit('11111111111', 'secret')

    expect(await screen.findByText('Informe um CPF válido')).toBeInTheDocument()
    // Only GET /me and the library's public page (name and look on the login screen).
    expect(fetchMock.mock.calls.map(([url]) => String(url))).toEqual([
      '/api/auth/me/',
      '/api/library/',
    ])
  })

  it('logs in with digits only and the CSRF token, then opens the home page', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'POST /api/auth/login/': { body: MARIA },
      'GET /api/health/': { body: { status: 'ok', database: 'ok' } },
    })
    renderWithProviders(<App />, { route: '/login' })

    await userEvent.click(await screen.findByLabelText('Manter conectado'))
    await fillAndSubmit('52998224725', 'Biblioteca#2026')

    expect(await screen.findByText('Olá, Maria!')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/auth/login/')).toEqual({
      cpf: '52998224725',
      password: 'Biblioteca#2026',
      remember_me: true,
    })
    const loginCall = fetchMock.mock.calls.find(([url]) => url === '/api/auth/login/')
    const headers = loginCall?.[1]?.headers as Record<string, string>
    expect(headers['X-CSRFToken']).toBe('test-csrf-token')
    expect(headers['Accept-Language']).toBe('pt-BR')
  })

  it('shows the error message from the API', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'POST /api/auth/login/': {
        status: 400,
        body: { code: 'invalid_credentials', detail: 'CPF ou senha inválidos.' },
      },
    })
    renderWithProviders(<App />, { route: '/login' })

    await fillAndSubmit('52998224725', 'wrong-password')

    expect(await screen.findByText('CPF ou senha inválidos.')).toBeInTheDocument()

    // After switching language the Portuguese message is no longer shown.
    await act(() => i18n.changeLanguage('en'))
    expect(screen.queryByText('CPF ou senha inválidos.')).not.toBeInTheDocument()
    await act(() => i18n.changeLanguage('pt-BR'))
  })

  it('offers to resend the confirmation email when the email is not verified', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'POST /api/auth/login/': {
        status: 403,
        body: { code: 'email_not_verified', detail: 'Confirme seu e-mail antes de entrar.' },
      },
    })
    renderWithProviders(<App />, { route: '/login' })

    await fillAndSubmit('52998224725', 'Biblioteca#2026')

    expect(await screen.findByText(/Confirme seu e-mail antes de entrar/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Reenviar e-mail de confirmação' })).toHaveAttribute(
      'href',
      '/resend-verification',
    )
  })
})
