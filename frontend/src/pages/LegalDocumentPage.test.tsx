import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { NOT_LOGGED_IN, mockApi, renderWithProviders } from '../test/render'

describe('LegalDocumentPage', () => {
  it('shows the current policy to anyone, with tables rendered', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'GET /api/legal/documents/privacy/': {
        body: {
          id: 2,
          kind: 'privacy',
          version: 1,
          title: 'Política de Privacidade',
          content: '## Dados\n\n| Dado | Uso |\n|---|---|\n| CPF | Login |',
          changes: '',
          published_at: '2026-12-01T10:00:00-03:00',
        },
      },
    })
    renderWithProviders(<App />, { route: '/privacy' })

    expect(
      await screen.findByRole('heading', { name: 'Política de Privacidade', level: 1 }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Versão 1, publicada em/)).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'CPF' })).toBeInTheDocument()
  })
})
