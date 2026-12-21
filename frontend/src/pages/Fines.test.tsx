import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const MEMBER = { ...MARIA, memberships: [{ library_id: 2, library_name: 'Central' }] }
const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 0 }],
}
const ITEM = {
  kind: 'book',
  id: 7,
  title: 'Dom Casmurro',
  detail: 'Machado de Assis',
  cover_url: '',
}
const CARLA = { id: 5, full_name: 'Carla Teste', cpf: '01311054693' }

function isoIn(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return d.toISOString().slice(0, 10)
}

function fine(extra: Record<string, unknown> = {}) {
  return {
    id: 70,
    status: 'open',
    status_display: 'Em aberto',
    reason: 'late',
    reason_display: 'Devolução atrasada',
    library: { id: 2, name: 'Central' },
    item: ITEM,
    registration_number: 1,
    due_date: isoIn(-10),
    ended_at: new Date().toISOString(),
    days_late: 3,
    late_fee: '5.00',
    damage_fee: '0.00',
    amount: '5.00',
    billed_to_guardian: false,
    created_at: new Date().toISOString(),
    paid_at: null,
    payment_method: '',
    waive_reason: '',
    closed_at: null,
    member: CARLA,
    handled_by: '',
    contact: null,
    ...extra,
  }
}

const money = (text: string) => new RegExp(text.replace('R$ ', 'R\\$\\s'))

describe('fines', () => {
  it('a damaged return asks for a replacement fee and charges the highest amount', async () => {
    const user = userEvent.setup()
    const late = {
      id: 41,
      status: 'active',
      status_display: 'Emprestado',
      library: { id: 2, name: 'Central' },
      item: ITEM,
      registration_number: 1,
      requested_at: '2026-12-01T10:00:00-03:00',
      hold_until: isoIn(-8),
      picked_up_at: '2026-12-01T11:00:00-03:00',
      due_date: isoIn(-3),
      returned_at: null,
      renewals: 0,
      renewals_left: 1,
      can_renew: false,
      from_reservation: false,
      someone_waiting: false,
      accrued_fee: '5.00',
      fine: null,
      member: CARLA,
      condition: 'good',
      replacement_value: '50.00',
    }
    const counts = { all: 1, active: 1, requested: 0, soon: 0, overdue: 1 }
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/loans/': {
        body: { count: 1, next: null, previous: null, results: [late], counts },
      },
      'POST /api/libraries/2/loans/41/return/': { body: { ...late, status: 'returned' } },
    })
    renderWithProviders(<App />, { route: '/library/2/loans' })
    expect(await screen.findByText(money('Multa até agora: R$ 5,00'))).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Registrar devolução' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(money('Será cobrada uma multa de R$ 5,00'))).toBeInTheDocument()

    await user.click(within(dialog).getByLabelText('Estado do exemplar agora'))
    await user.click(await screen.findByRole('option', { name: 'Danificado', hidden: true }))
    expect(within(dialog).getByRole('switch', { name: 'Cobrar taxa de reposição?' })).toBeChecked()
    const amount = within(dialog).getByRole('textbox', { name: 'Taxa de reposição' })
    expect(amount).toHaveValue('R$ 50,00')
    expect(
      within(dialog).getByText(money('Será cobrada uma multa de R$ 50,00')),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Só o maior valor é cobrado, não a soma.')).toBeInTheDocument()

    await user.clear(amount)
    await user.type(amount, '12')
    expect(
      within(dialog).getByText(money('Será cobrada uma multa de R$ 12,00')),
    ).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Registrar devolução' }))
    expect(await screen.findByText(money('Multa cobrada: R$ 12,00'))).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/loans/41/return/')).toEqual({
      condition: 'damaged',
      notes: '',
      charge: 12,
    })
  })

  it('members see their fines, pay online and get a home notice', async () => {
    const user = userEvent.setup()
    let paid = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/health/': { body: { status: 'ok', database: 'ok' } },
      'GET /api/loans/': { body: [] },
      'GET /api/reservations/': { body: [] },
      'GET /api/fines/': () => ({
        body: [
          paid ? fine({ status: 'pending', payment_method: 'online' }) : fine(),
          fine({
            id: 71,
            status: 'waived',
            reason: 'damage',
            days_late: 0,
            waive_reason: 'Primeira vez',
            amount: '2.00',
          }),
        ],
      }),
      'POST /api/fines/70/pay-online/': () => {
        paid = true
        return { body: fine({ status: 'pending' }) }
      },
    })
    renderWithProviders(<App />, { route: '/' })
    expect(
      await screen.findByText(money('Você tem R$ 5,00 em multas em aberto')),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('link', { name: 'Ver multas' }))

    expect(await screen.findByRole('radio', { name: 'Multas (1)' })).toBeChecked()
    expect(screen.getByText('Devolvido com 3 dias de atraso')).toBeInTheDocument()
    expect(screen.getByText('Perdoada: Primeira vez')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Pagar online' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/Pagamento simulado/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: money('Pagar R$ 5,00') }))
    expect(await screen.findByText(/Aguardando a confirmação da biblioteca/)).toBeInTheDocument()
    expect(await screen.findByText('Aguardando confirmação')).toBeInTheDocument()
    expect(fetchMock).toHaveBeenCalledWith('/api/fines/70/pay-online/', expect.anything())
  })

  it('staff register payments, waive with a reason and see who to contact', async () => {
    const user = userEvent.setup()
    const counts = { pending: 1, open: 2, weeks4: 1, weeks8: 1, closed: 0 }
    const old = fine({
      id: 72,
      created_at: '2026-09-01T10:00:00-03:00',
      billed_to_guardian: true,
      member: { id: 6, full_name: 'Bruno Teste', cpf: '35852250473' },
      contact: { name: 'Rosa Responsável', phone: '11999990000', email: '', is_guardian: true },
    })
    const page = (results: unknown[]) => ({
      body: { count: results.length, next: null, previous: null, results, counts, owed: '10.00' },
    })
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/fines/?status=open': page([fine(), { ...old, contact: null }]),
      'GET /api/libraries/2/fines/?status=weeks8': page([old]),
      'POST /api/libraries/2/fines/70/pay/': { body: fine({ status: 'paid' }) },
      'POST /api/libraries/2/fines/72/waive/': { body: fine({ id: 72, status: 'waived' }) },
    })
    renderWithProviders(<App />, { route: '/library/2/fines' })
    expect(await screen.findByText(money('R$ 10,00 em aberto'))).toBeInTheDocument()
    expect(screen.getByText('1 pagamento para confirmar')).toBeInTheDocument()
    expect(screen.queryByText(/Rosa/)).not.toBeInTheDocument()

    const [first] = screen.getAllByRole('button', { name: 'Registrar pagamento' })
    await user.click(first)
    let dialog = await screen.findByRole('dialog')
    await user.click(within(dialog).getByText('Pix'))
    await user.click(within(dialog).getByRole('button', { name: 'Registrar pagamento' }))
    expect(await screen.findByText('Pagamento registrado.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/fines/70/pay/')).toEqual({ method: 'pix' })

    await user.click(screen.getByRole('radio', { name: '+8 semanas (1)' }))
    expect(await screen.findByText('Responsável: Rosa Responsável')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: '(11) 99999-0000' })).toHaveAttribute(
      'href',
      'tel:11999990000',
    )
    expect(screen.getByText(/medidas legais cabíveis/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Perdoar' }))
    dialog = await screen.findByRole('dialog')
    const confirm = within(dialog).getByRole('button', { name: 'Perdoar multa' })
    expect(confirm).toBeDisabled()
    await user.type(within(dialog).getByRole('textbox', { name: 'Motivo' }), 'Acordo com a família')
    await user.click(confirm)
    expect(await screen.findByText('Multa perdoada.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/libraries/2/fines/72/waive/')).toEqual({
      reason: 'Acordo com a família',
    })
  })
})
