import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, privacyInfo, renderWithProviders, requestBody } from '../test/render'

const CENTRAL = {
  id: 1,
  name: 'Biblioteca Central',
  city: 'São Paulo',
  state: 'SP',
  request_status: null,
  rejection_reason: null,
}

const MINOR = { ...MARIA, is_minor: true }

describe('LibrariesPage', () => {
  it('joins a library and switches to it', async () => {
    let joined = false
    mockApi({
      'GET /api/auth/me/': () => ({
        body: joined
          ? { ...MARIA, memberships: [{ library_id: 1, library_name: 'Biblioteca Central' }] }
          : MARIA,
      }),
      'GET /api/libraries/': () => ({ body: [{ ...CENTRAL, is_member: joined }] }),
      'GET /api/libraries/1/privacy/': privacyInfo(1),
      'POST /api/libraries/1/join/': () => {
        joined = true
        return { status: 204 }
      },
    })
    renderWithProviders(<App />, { route: '/libraries' })

    await userEvent.click(await screen.findByRole('button', { name: 'Entrar' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Entrar' }))

    expect(
      await screen.findByText('Você agora é membro de Biblioteca Central.'),
    ).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Sair da biblioteca' })).toBeInTheDocument()
    expect(localStorage.getItem('activeContext')).toBe('member:1')
  })

  it('asks for confirmation before leaving', async () => {
    mockApi({
      'GET /api/auth/me/': {
        body: { ...MARIA, memberships: [{ library_id: 1, library_name: 'Biblioteca Central' }] },
      },
      'GET /api/libraries/': { body: [{ ...CENTRAL, is_member: true }] },
      'POST /api/libraries/1/leave/': { status: 204 },
    })
    renderWithProviders(<App />, { route: '/libraries' })

    await userEvent.click(await screen.findByRole('button', { name: 'Sair da biblioteca' }))

    expect(await screen.findByText(/Tem certeza de que deseja sair/)).toBeInTheDocument()
  })

  it('warns when the profile is incomplete', async () => {
    mockApi({
      'GET /api/auth/me/': { body: { ...MARIA, profile_complete: false } },
      'GET /api/libraries/': { body: [] },
    })
    renderWithProviders(<App />, { route: '/libraries' })

    expect(await screen.findByText(/Complete seus dados pessoais/)).toBeInTheDocument()
  })
  it('a minor asks to join and waits for approval', async () => {
    let requested = false
    mockApi({
      'GET /api/auth/me/': { body: MINOR },
      'GET /api/libraries/': () => ({
        body: [{ ...CENTRAL, is_member: false, request_status: requested ? 'pending' : null }],
      }),
      'GET /api/libraries/1/privacy/': privacyInfo(1),
      'POST /api/libraries/1/join/': () => {
        requested = true
        return { status: 202, body: { status: 'pending', detail: 'Pedido enviado.' } }
      },
    })
    renderWithProviders(<App />, { route: '/libraries' })

    await userEvent.click(await screen.findByRole('button', { name: 'Pedir para entrar' }))
    await userEvent.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: 'Pedir para entrar' }),
    )

    expect(await screen.findByText('Pedido enviado.')).toBeInTheDocument()
    expect(await screen.findByText('Aguardando aprovação')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Pedir para entrar' })).not.toBeInTheDocument()
    expect(localStorage.getItem('activeContext')).toBeNull()
  })

  it('shows the reason of a refused request and lets the minor ask again', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MINOR },
      'GET /api/libraries/': {
        body: [
          {
            ...CENTRAL,
            is_member: false,
            request_status: 'rejected',
            rejection_reason: 'Responsável não veio',
          },
        ],
      },
    })
    renderWithProviders(<App />, { route: '/libraries' })

    expect(await screen.findByText('Pedido recusado: Responsável não veio')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pedir novamente' })).toBeInTheDocument()
  })

  it('shows the library policy and sends the accepted version', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MARIA },
      'GET /api/libraries/': { body: [{ ...CENTRAL, is_member: false }] },
      'GET /api/libraries/1/privacy/': privacyInfo(1, {
        policy: {
          version: 2,
          published_at: '2026-12-01T10:00:00-03:00',
          content: '## Câmeras',
          changes: '',
        },
        dpo: { name: 'Fernanda Rocha', email: 'dpo@example.com', phone: '' },
      }),
      'POST /api/libraries/1/join/': { status: 204 },
    })
    renderWithProviders(<App />, { route: '/libraries' })

    await userEvent.click(await screen.findByRole('button', { name: 'Entrar' }))
    const dialog = await screen.findByRole('dialog')
    expect(
      await within(dialog).findByText('Política de privacidade da biblioteca (versão 2)'),
    ).toBeInTheDocument()
    expect(within(dialog).getByRole('heading', { name: 'Câmeras' })).toBeInTheDocument()
    expect(within(dialog).getByText('Fernanda Rocha')).toBeInTheDocument()
    const confirm = within(dialog).getByRole('button', { name: 'Entrar' })
    expect(confirm).toBeDisabled()
    await userEvent.click(within(dialog).getByRole('checkbox', { name: /Li e aceito/ }))
    await userEvent.click(confirm)

    await screen.findByText('Você agora é membro de Biblioteca Central.')
    expect(requestBody(fetchMock, 'POST /api/libraries/1/join/')).toEqual({ policy_version: 2 })
  })
})
