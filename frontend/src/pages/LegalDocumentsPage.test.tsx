import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { mockApi, renderWithProviders, requestBody, staffUser } from '../test/render'

const OWNER = staffUser('owner')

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

describe('LegalDocumentsPage', () => {
  it('lists versions and publishes a new one starting from the current text', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: OWNER },
      'GET /api/library/legal/': { body: [TERMS_V1] },
      'POST /api/library/legal/': {
        status: 201,
        body: { ...TERMS_V1, id: 3, version: 2, changes_pt: 'Novo prazo' },
      },
    })
    renderWithProviders(<App />, { route: '/staff/legal' })

    expect(await screen.findByText('Primeira versão')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Publicar nova versão' }))

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByLabelText(/Texto \(português\)/)).toHaveValue('Texto v1')
    await userEvent.type(within(dialog).getByLabelText(/Resumo das mudanças \(português\)/), 'Novo prazo')
    await userEvent.type(within(dialog).getByLabelText(/Resumo das mudanças \(inglês\)/), 'New period')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Publicar' }))

    expect(await screen.findByText('Versão 2 publicada')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/library/legal/')).toEqual({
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

describe('LegalDocumentsPage access', () => {
  it('only owners open it', async () => {
    mockApi({ 'GET /api/auth/me/': { body: staffUser('manager') } })
    renderWithProviders(<App />, { route: '/staff/legal' })
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
  })
})
