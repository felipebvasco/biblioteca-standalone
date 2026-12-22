import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders } from '../test/render'

const MEMBER = { ...MARIA, membership: { status: 'member' as const, rejection_reason: null } }
const RULES = {
  loan_days: 7,
  renewals_allowed: 1,
  max_active: 5,
  pickup_days: 1,
  max_reservations: 3,
}
const BOOK = {
  id: 7,
  title: 'Dom Casmurro',
  subtitle: '',
  authors: 'Machado de Assis',
  year: 1899,
  cover_url: '',
  age_rating: 'L',
  age_rating_display: 'Livre',
  genres: [],
  copies_total: 1,
  copies_available: 0,
  age_restricted: false,
  is_active: true,
  isbn: '',
  publisher: '',
  edition: '',
  pages: null,
  language: '',
  synopsis: '',
  shelf_location: '',
  classification: '',
  my_loan: null,
  my_reservation: null,
}
const ITEM = {
  kind: 'book',
  id: 7,
  title: 'Dom Casmurro',
  detail: 'Machado de Assis',
  cover_url: '',
}

function reservation(extra: Record<string, unknown> = {}) {
  return {
    id: 9,
    status: 'waiting',
    library: { id: 2, name: 'Central' },
    item: ITEM,
    created_at: '2026-12-09T10:00:00-03:00',
    position: 2,
    blocked: null,
    ...extra,
  }
}

describe('waiting lines', () => {
  it('with no copy free, a member joins the line and sees their place', async () => {
    const user = userEvent.setup()
    let joined = false
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/library/books/7/': () => ({
        body: joined ? { ...BOOK, my_reservation: { id: 9, position: 2, blocked: null } } : BOOK,
      }),
      'GET /api/library/loan-settings/': { body: RULES },
      'POST /api/library/books/7/reserve/': () => {
        joined = true
        return { status: 201, body: reservation() }
      },
    })
    renderWithProviders(<App />, { route: '/catalog/7' })
    await user.click(await screen.findByRole('button', { name: 'Entrar na fila de espera' }))
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText(/Nenhum exemplar está livre agora/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Entrar na fila' }))
    expect(await screen.findByText('Você entrou na fila: 2º lugar.')).toBeInTheDocument()
    expect(await screen.findByText('Você é o 2º da fila')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sair da fila' })).toBeInTheDocument()
  })

  it('tells a member they would be skipped, and why', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/library/books/7/': {
        body: {
          ...BOOK,
          my_reservation: {
            id: 9,
            position: 1,
            blocked: { code: 'limit_reached', message: 'Você já tem 5 itens.' },
          },
        },
      },
    })
    renderWithProviders(<App />, { route: '/catalog/7' })
    expect(await screen.findByText('Você é o 1º da fila')).toBeInTheDocument()
    expect(
      screen.getByText(/você seria pulado \(sem perder o lugar\): Você já tem 5 itens/),
    ).toBeInTheDocument()
  })

  it('my loans lists the lines; a copy that arrived is announced on the home page', async () => {
    const user = userEvent.setup()
    let inLine = true
    const arrived = {
      id: 30,
      status: 'requested',
      status_display: 'Aguardando retirada',
      library: { id: 2, name: 'Central' },
      item: { ...ITEM, id: 8, title: 'Iracema' },
      registration_number: 3,
      requested_at: '2026-12-09T10:00:00-03:00',
      hold_until: '2026-12-10',
      picked_up_at: null,
      due_date: null,
      renewals: 0,
      renewals_left: 1,
      can_renew: false,
      from_reservation: true,
      someone_waiting: false,
      returned_at: null,
      closed_at: null,
    }
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/health/': { body: { status: 'ok', database: 'ok' } },
      'GET /api/loans/': { body: [arrived] },
      'GET /api/fines/': { body: [] },
      'GET /api/reservations/': () => ({ body: inLine ? [reservation()] : [] }),
      'POST /api/reservations/9/cancel/': () => {
        inLine = false
        return { status: 204 }
      },
    })
    renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByText('Seu item da fila chegou!')).toBeInTheDocument()
    expect(screen.getByText(/"Iracema" está separado para você/)).toBeInTheDocument()
    expect(screen.getByText(/1 na fila/)).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: 'Ver todos' }))
    expect(await screen.findByText('Chegou da sua fila!')).toBeInTheDocument()
    expect(screen.queryByText('Você é o 2º da fila')).not.toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'Na fila (1)' }))
    expect(await screen.findByText('Você é o 2º da fila')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Sair da fila' }))
    await user.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: 'Sair da fila' }),
    )
    expect(await screen.findByText('Você saiu da fila.')).toBeInTheDocument()
    expect(await screen.findByText(/Você não está em nenhuma fila/)).toBeInTheDocument()
  })

  it('staff see the whole line on the book page', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': {
        body: {
          ...MARIA,
          staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
        },
      },
      'GET /api/library/books/7/': { body: { ...BOOK, queue_length: 2 } },
      'GET /api/library/books/7/copies/': { body: [] },
      'GET /api/library/books/7/queue/': {
        body: [
          {
            ...reservation({
              position: 1,
              blocked: { code: 'overdue', message: 'Tem item atrasado.' },
            }),
            member: { id: 5, full_name: 'Bruno Teste', cpf: '35852250473' },
          },
          {
            ...reservation({ id: 10 }),
            member: { id: 6, full_name: 'Carla Teste', cpf: '01311054693' },
          },
        ],
      },
    })
    renderWithProviders(<App />, { route: '/catalog/7' })
    await user.click(await screen.findByRole('button', { name: 'Fila de espera (2)' }))
    const dialog = await screen.findByRole('dialog')
    expect(await within(dialog).findByText('Bruno Teste')).toBeInTheDocument()
    expect(within(dialog).getByText(/Não pode pegar agora: Tem item atrasado/)).toBeInTheDocument()
    expect(within(dialog).getByText('Carla Teste')).toBeInTheDocument()
  })

  it('staff are asked before removing someone from a line', async () => {
    const user = userEvent.setup()
    let removed = false
    mockApi({
      'GET /api/auth/me/': {
        body: {
          ...MARIA,
          staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
        },
      },
      'GET /api/library/books/7/': { body: { ...BOOK, queue_length: 1 } },
      'GET /api/library/books/7/copies/': { body: [] },
      'GET /api/library/books/7/queue/': () => ({
        body: removed
          ? []
          : [
              {
                ...reservation({ id: 10 }),
                member: { id: 6, full_name: 'Carla Teste', cpf: '01311054693' },
              },
            ],
      }),
      'POST /api/library/reservations/10/remove/': () => {
        removed = true
        return { status: 204 }
      },
    })
    renderWithProviders(<App />, { route: '/catalog/7' })
    await user.click(await screen.findByRole('button', { name: 'Fila de espera (1)' }))
    const line = await screen.findByRole('dialog')
    await user.click(await within(line).findByRole('button', { name: 'Remover' }))
    // Nothing is removed until the question is answered.
    expect(removed).toBe(false)
    const question = await screen.findByRole('dialog', { name: 'Remover Carla Teste da fila?' })
    expect(within(question).getByText(/perde a posição na fila/)).toBeInTheDocument()
    await user.click(within(question).getByRole('button', { name: 'Remover' }))
    await waitFor(() => expect(removed).toBe(true))
  })

  it('the Filas page lists titles with people waiting and opens the line', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': {
        body: {
          ...MARIA,
          staff_role: { role: 'worker' as const, pending_requests: 0, open_privacy_requests: 0 },
        },
      },
      'GET /api/library/queues/?page=1': {
        body: {
          count: 2,
          next: null,
          previous: null,
          results: [
          {
            item: ITEM,
            waiting: 2,
            waiting_since: '2026-12-02T10:00:00-03:00',
            copies: { total: 1, free: 0, on_loan: 1, awaiting_pickup: 0, unavailable: 0 },
            next_due: '2026-12-14',
          },
          {
            item: {
              kind: 'issue',
              id: 3,
              issue_id: 11,
              title: 'Piauí',
              detail: '200',
              cover_url: '',
            },
            waiting: 1,
            waiting_since: '2026-12-05T10:00:00-03:00',
            copies: { total: 1, free: 1, on_loan: 0, awaiting_pickup: 0, unavailable: 0 },
            next_due: null,
          },
          ],
        },
      },
      'GET /api/library/issues/11/queue/': {
        body: [
          {
            ...reservation({ position: 1 }),
            member: { id: 6, full_name: 'Carla Teste', cpf: '01311054693' },
          },
        ],
      },
    })
    renderWithProviders(<App />, { route: '/staff/queues' })
    expect(await screen.findByText('2 na fila')).toBeInTheDocument()
    expect(screen.getByText('Revista · Nº 200')).toBeInTheDocument()
    expect(screen.getByText(/Próxima devolução prevista: .*14\/12/)).toBeInTheDocument()
    expect(screen.getByText(/ninguém da fila pode pegá-lo agora/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Ver a fila de Piauí/ }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/Fila de espera · Piauí/)).toBeInTheDocument()
    expect(await within(dialog).findByText('Carla Teste')).toBeInTheDocument()
  })
})
