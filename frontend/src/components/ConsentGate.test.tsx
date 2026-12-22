import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders } from '../test/render'

const FIRST_TIME = [
  { id: 1, kind: 'terms', version: 1, title: 'Termos de Uso', changes: '', first_acceptance: true },
  {
    id: 2,
    kind: 'privacy',
    version: 1,
    title: 'Política de Privacidade',
    changes: '',
    first_acceptance: true,
  },
]

const UPDATED = [
  {
    id: 3,
    kind: 'terms',
    version: 2,
    title: 'Termos de Uso',
    changes: 'Mudamos o **prazo de guarda**.',
    first_acceptance: false,
  },
]

describe('ConsentGate', () => {
  it('blocks the app until the documents are accepted', async () => {
    let accepted = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({
        body: { ...MARIA, pending_documents: accepted ? [] : FIRST_TIME },
      }),
      'GET /api/health/': { body: { status: 'ok', database: 'ok' } },
      'POST /api/legal/accept/': () => {
        accepted = true
        return { status: 204 }
      },
    })
    renderWithProviders(<App />)

    expect(
      await screen.findByRole('heading', { name: 'Termos de Uso e Política de Privacidade' }),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Olá/)).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Concordo' }))

    expect(await screen.findByText(/Olá, Maria/)).toBeInTheDocument()
    const acceptCall = fetchMock.mock.calls.find(([url]) => url === '/api/legal/accept/')
    expect(JSON.parse(String(acceptCall?.[1]?.body))).toEqual({ document_ids: [1, 2] })
  })

  it('shows only the summary of changes for a new version', async () => {
    mockApi({ 'GET /api/auth/me/': { body: { ...MARIA, pending_documents: UPDATED } } })
    renderWithProviders(<App />)

    expect(
      await screen.findByRole('heading', { name: 'Atualizamos nossos termos' }),
    ).toBeInTheDocument()
    expect(screen.getByText('prazo de guarda')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Ler o texto completo: Termos de Uso' })).toHaveAttribute(
      'href',
      '/terms',
    )
  })

  it('logs out when the person does not agree', async () => {
    let loggedIn = true
    mockApi({
      'GET /api/auth/me/': () =>
        loggedIn
          ? { body: { ...MARIA, pending_documents: UPDATED } }
          : { status: 403, body: { detail: 'x' } },
      'POST /api/auth/logout/': () => {
        loggedIn = false
        return { status: 204 }
      },
    })
    renderWithProviders(<App />)

    await userEvent.click(
      await screen.findByRole('button', { name: 'Não concordo e quero sair' }),
    )
    await waitFor(() => expect(screen.getByRole('button', { name: 'Entrar' })).toBeInTheDocument())
  })
})
