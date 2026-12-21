import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import i18n from '../i18n'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const MEMBER = { ...MARIA, membership: { status: 'member' as const, rejection_reason: null } }

describe('preferences', () => {
  it('turns reminders off and changes the email language', async () => {
    const user = userEvent.setup()
    let me = { ...MEMBER }
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({ body: me }),
      'PATCH /api/auth/me/preferences/': (init) => {
        me = { ...me, ...JSON.parse(String(init.body)) }
        return { body: me }
      },
    })
    renderWithProviders(<App />, { route: '/preferences' })
    const reminders = await screen.findByRole('switch', { name: /Lembretes e comprovantes/ })
    expect(reminders).toBeChecked()
    expect(screen.getByText(/Quando chega a sua vez na fila/)).toBeInTheDocument()

    await user.click(reminders)
    expect(await screen.findByText('Preferências salvas.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PATCH /api/auth/me/preferences/')).toEqual({
      email_reminders: false,
    })
    expect(screen.getByRole('switch', { name: /Lembretes e comprovantes/ })).not.toBeChecked()

    await user.click(screen.getByText('English'))
    expect(await screen.findByRole('heading', { name: 'Preferences' })).toBeInTheDocument()
    // The confirmation comes in the language just chosen.
    expect(await screen.findByText('Preferences saved.')).toBeInTheDocument()
    expect(me.language).toBe('en')
    await i18n.changeLanguage('pt-BR')
  })

  it('a person who never chose a language gets the current one saved', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: { ...MEMBER, language: '' } },
      'GET /api/health/': { body: { status: 'ok', database: 'ok' } },
      'GET /api/loans/': { body: [] },
      'GET /api/reservations/': { body: [] },
      'GET /api/fines/': { body: [] },
      'PATCH /api/auth/me/preferences/': { body: { ...MEMBER, language: 'pt-br' } },
    })
    renderWithProviders(<App />, { route: '/' })
    await screen.findAllByText(/Maria/)
    expect(requestBody(fetchMock, 'PATCH /api/auth/me/preferences/')).toEqual({
      language: 'pt-br',
    })
  })
})
