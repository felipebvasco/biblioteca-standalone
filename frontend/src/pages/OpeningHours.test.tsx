import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { LIBRARY, MARIA, mockApi, renderWithProviders, requestBody } from '../test/render'

const MANAGER = {
  ...MARIA,
  staff_role: { role: 'manager' as const, pending_requests: 0, open_privacy_requests: 0 },
}
const MEMBER = { ...MARIA, membership: { status: 'member' as const, rejection_reason: null } }
const RULES = {
  loan_days: 7,
  renewals_allowed: 1,
  max_active: 5,
  pickup_days: 1,
  max_reservations: 3,
  default_replacement_value: '50.00',
  fine_days: 30,
}
const WEEKLY = [0, 1, 2, 3, 4, 5, 6].map((weekday) =>
  weekday < 5
    ? { weekday, opens: '08:00', closes: '18:00' }
    : { weekday, opens: null, closes: null },
)
const NATAL = {
  kind: 'national',
  id: null,
  date: '2026-12-25',
  end_date: null,
  name: 'Natal',
  opens: null,
  closes: null,
  usual_opens: '08:00',
  usual_closes: '18:00',
}
const CARNAVAL = {
  ...NATAL,
  id: 9,
  date: '2027-02-09',
  name: 'Carnaval',
  opens: '13:00',
  closes: '18:00',
}
const RECESSO = {
  kind: 'library',
  id: 5,
  date: '2026-12-28',
  end_date: '2026-12-30',
  name: 'Recesso de fim de ano',
  opens: null,
  closes: null,
}
const SCHEDULE = {
  weekly: WEEKLY,
  status: { open_now: true, closes_at: '18:00', next_opening: null },
  upcoming: [NATAL, RECESSO, CARNAVAL],
  can_edit: true,
}

describe('opening hours', () => {
  it('managers open on Saturdays, open on a holiday and add a closed day', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MANAGER },
      'GET /api/library/loan-settings/': { body: RULES },
      'GET /api/library/loan-profiles/': { body: [] },
      'GET /api/library/schedule/': { body: SCHEDULE },
      'PUT /api/library/schedule/': { body: SCHEDULE },
      'POST /api/library/special-days/': { status: 201, body: { id: 11 } },
      'GET /api/library/special-days/impact/?date=2027-01-15': {
        body: { returns: 3, pickups: 1, moves_to: '2027-01-18' },
      },
    })
    renderWithProviders(<App />, { route: '/staff/settings' })

    const saturday = await screen.findByRole('switch', { name: 'Abre sábado' })
    expect(saturday).not.toBeChecked()
    await user.click(saturday)
    await user.click(screen.getByRole('button', { name: 'Salvar horário' }))
    await waitFor(() =>
      expect(requestBody(fetchMock, 'PUT /api/library/schedule/')).toEqual({
        days: WEEKLY.map((d) => (d.weekday === 5 ? { ...d, opens: '08:00', closes: '18:00' } : d)),
      }),
    )

    // Carnaval is already open with its own hours; Natal is closed until opened.
    expect(screen.getByLabelText('Abre às (Carnaval)')).toHaveValue('13:00')
    await user.click(screen.getByRole('button', { name: 'Abrir neste dia' }))
    await waitFor(() =>
      expect(requestBody(fetchMock, 'POST /api/library/special-days/')).toEqual({
        date: '2026-12-25',
        for_holiday: true,
        opens: '08:00',
        closes: '18:00',
      }),
    )
    expect(screen.getByText('Recesso de fim de ano')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: '+ Adicionar dia' }))
    const from = screen.getByLabelText(/^De/)
    await user.type(from, '15012027')
    expect(
      await screen.findByText(/3 devoluções e 1 retirada passam para o próximo dia aberto/),
    ).toBeInTheDocument()
    await user.click(screen.getByText('Horário especial'))
    expect(screen.queryByText(/3 devoluções/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Fecha às')).toHaveValue('12:00')
  })

  it('members see whether the library is open, its hours and the next special days', async () => {
    mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/library/': {
        body: {
          id: 2,
          name: 'Biblioteca Central',
          phone: '1133334444',
          email: 'contato@biblioteca.example',
          cep: '01310100',
          street: 'Av. Paulista',
          number: '500',
          complement: '',
          neighborhood: 'Bela Vista',
          city: 'São Paulo',
          state: 'SP',
          branding: LIBRARY.branding,
        },
      },
      'GET /api/library/schedule/': { body: { ...SCHEDULE, can_edit: false } },
    })
    renderWithProviders(<App />, { route: '/library' })
    expect(await screen.findByText('Aberta agora')).toBeInTheDocument()
    expect(screen.getByText('Fecha às 18h')).toBeInTheDocument()
    const monday = screen.getByRole('row', { name: /Segunda-feira/ })
    expect(within(monday).getByText('8h às 18h')).toBeInTheDocument()
    expect(within(screen.getByRole('row', { name: /Domingo/ })).getByText('Fechada')).toBeVisible()
    expect(screen.getByText('Carnaval')).toBeInTheDocument()
    expect(screen.getByText('13h às 18h')).toBeInTheDocument()
    expect(screen.getByText('Recesso de fim de ano')).toBeInTheDocument()
    // The privacy card shares the address's column, so it never waits below the long hours card.
    const privacy = await screen.findByText('Privacidade na biblioteca')
    const addressColumn = screen.getByText(/Av\. Paulista, 500/).closest('.mantine-Grid-col')
    expect(addressColumn).not.toBeNull()
    expect(addressColumn).toContainElement(privacy)
    expect(addressColumn).not.toContainElement(screen.getByText('Aberta agora'))
  })
})
