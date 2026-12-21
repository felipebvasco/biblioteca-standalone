import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { NOT_LOGGED_IN, mockApi, renderWithProviders, requestBody } from '../test/render'

describe('VerifyEmailPage', () => {
  it('confirms the email using the link parameters, once', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'POST /api/auth/verify-email/': { body: { detail: 'E-mail confirmado.' } },
    })
    renderWithProviders(<App />, { route: '/verify-email?uid=MQ&token=abc-123' })

    expect(await screen.findByText('E-mail confirmado.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/auth/verify-email/')).toEqual({
      uid: 'MQ',
      token: 'abc-123',
    })
    const verifyCalls = fetchMock.mock.calls.filter(([url]) => url === '/api/auth/verify-email/')
    expect(verifyCalls).toHaveLength(1)
  })

  it('shows the error and offers a new link when the token is invalid', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'POST /api/auth/verify-email/': {
        status: 400,
        body: { code: 'invalid_token', detail: 'Este link de confirmação é inválido ou expirou.' },
      },
    })
    renderWithProviders(<App />, { route: '/verify-email?uid=MQ&token=bad' })

    expect(
      await screen.findByText('Este link de confirmação é inválido ou expirou.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Pedir um novo link' })).toBeInTheDocument()
  })
})
