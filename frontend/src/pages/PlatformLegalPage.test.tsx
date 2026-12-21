import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const ADMIN = { ...MARIA, is_platform_admin: true }

const TERMS_V1 = {
  id: 1,
  kind: 'terms',
  version: 1,
  title_pt: 'Termos de Uso',
  title_en: 'Terms of Use',
  content_pt: 'Texto v1',
  content_en: 'Text v1',
  changes_pt: '',
  changes_en: '',
  published_at: '2026-12-01T10:00:00-03:00',
  published_by_name: '',
}

describe('PlatformLegalPage', () => {
  it('lists versions and publishes a new one starting from the current text', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: ADMIN },
      'GET /api/platform/legal/': { body: [TERMS_V1] },
      'POST /api/platform/legal/': {
        status: 201,
        body: { ...TERMS_V1, id: 3, version: 2, changes_pt: 'Novo prazo' },
      },
    })
    renderWithProviders(<App />, { route: '/platform/legal' })

    expect(await screen.findByText('Primeira versão')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Publicar nova versão' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText(/Texto \(português\)/)).toHaveValue('Texto v1')
    await userEvent.type(within(dialog).getByLabelText(/Resumo das mudanças \(português\)/), 'Novo prazo')
    await userEvent.type(within(dialog).getByLabelText(/Resumo das mudanças \(inglês\)/), 'New period')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Publicar' }))

    expect(await screen.findByText('Versão 2 publicada')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/platform/legal/')).toEqual({
      kind: 'terms',
      title_pt: 'Termos de Uso',
      title_en: 'Terms of Use',
      content_pt: 'Texto v1',
      content_en: 'Text v1',
      changes_pt: 'Novo prazo',
      changes_en: 'New period',
    })
  })
})
