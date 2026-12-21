import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { MARIA, mockApi, renderWithProviders } from '../test/render'

const MEMBER = {
  ...MARIA,
  memberships: [
    { library_id: 2, library_name: 'Central' },
    { library_id: 3, library_name: 'Bairro' },
  ],
}
const WORKER = {
  ...MARIA,
  staff_roles: [{ library_id: 2, library_name: 'Central', role: 'worker', pending_requests: 0 }],
}
const CARD = {
  library_id: 2,
  library_name: 'Central',
  number: '2291 4060',
  member_since: '2025-03-11',
  blocked: false,
  block_ends_on: null,
}

describe('library cards', () => {
  it('a member sees a card per library, downloads it and adds a photo with consent', async () => {
    const user = userEvent.setup()
    let photoVersion: number | null = null
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/cards/': () => ({
        body: {
          full_name: 'Maria da Silva',
          is_minor: false,
          photo_version: photoVersion,
          cards: [
            CARD,
            {
              ...CARD,
              library_id: 3,
              library_name: 'Bairro',
              number: '6307 2148',
              blocked: true,
              block_ends_on: '2026-12-20',
            },
          ],
        },
      }),
      'POST /api/cards/photo/': () => {
        photoVersion = 1
        return { status: 201, body: { photo_version: 1 } }
      },
    })
    const { container } = renderWithProviders(<App />, { route: '/card' })

    const card = await screen.findByRole('region', { name: 'Carteirinha de Central' })
    expect(within(card).getByText('2291 4060')).toBeInTheDocument()
    expect(within(card).getByText('Ativo')).toBeInTheDocument()
    expect(within(card).getByText('MS')).toBeInTheDocument()
    expect(within(card).queryByText(/529/)).not.toBeInTheDocument()
    expect(within(card).getByRole('img', { name: 'QR code da carteirinha 2291 4060' })).toHaveAttribute(
      'src',
      '/api/cards/2/qr.svg?n=22914060',
    )
    expect(screen.getByRole('link', { name: 'Baixar PDF' })).toHaveAttribute(
      'href',
      '/api/cards/2/pdf/',
    )

    await user.click(screen.getByRole('radio', { name: 'Bairro' }))
    const other = await screen.findByRole('region', { name: 'Carteirinha de Bairro' })
    expect(within(other).getByText('Bloqueado')).toBeInTheDocument()
    expect(within(other).getByText(/Bloqueado até 20\/12\/2026/)).toBeInTheDocument()

    const input = container.ownerDocument.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['x'], 'eu.png', { type: 'image/png' }))
    await user.click(screen.getByRole('button', { name: 'Salvar foto' }))
    expect(await screen.findByText('Marque a autorização para salvar a foto.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)

    await user.click(screen.getByRole('checkbox', { name: /Autorizo o uso desta foto/ }))
    await user.click(screen.getByRole('button', { name: 'Salvar foto' }))
    expect(await screen.findByText('Foto salva.')).toBeInTheDocument()
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'POST')!
    const form = init!.body as FormData
    expect(form.get('consent')).toBe('true')
    expect((form.get('photo') as File).name).toBe('eu.png')
    expect(
      await screen.findByRole('img', { name: 'Foto de Maria da Silva' }),
    ).toHaveAttribute('src', '/api/cards/photo/?v=1')
  })

  it('a card number at the Balcão opens the member, and staff can issue a new number', async () => {
    const user = userEvent.setup()
    let number = '2291 4060'
    mockApi({
      'GET /api/auth/me/': { body: WORKER },
      'GET /api/libraries/2/circulation/': { body: { pickups: [], overdue: [] } },
      'GET /api/libraries/2/circulation/members/?q=22914060': {
        body: [{ id: 5, full_name: 'Carla Teste', cpf: '01311054693', card_match: true }],
      },
      'GET /api/libraries/2/circulation/members/5/': () => ({
        body: {
          member: {
            id: 5,
            full_name: 'Carla Teste',
            cpf: '01311054693',
            is_minor: false,
            has_photo: false,
          },
          card: { number },
          loans: [],
          max_active: 5,
          has_overdue: false,
          fines: [],
          block: null,
          past_blocks: [],
        },
      }),
      'GET /api/libraries/2/members/5/card/': () => ({
        body: { full_name: 'Carla Teste', has_photo: false, card: { ...CARD, number } },
      }),
      'POST /api/libraries/2/members/5/card/regenerate/': () => {
        number = '6307 2148'
        return { status: 201, body: { number } }
      },
    })
    renderWithProviders(<App />, { route: '/library/2/circulation' })
    const search = await screen.findByRole('textbox', { name: 'Buscar membro' })
    await user.type(search, '22914060')

    expect(await screen.findByText(/carteirinha 2291 4060/)).toBeInTheDocument()
    expect(search).toHaveValue('')

    await user.click(screen.getByRole('button', { name: 'Ver carteirinha' }))
    const view = await screen.findByRole('dialog', { name: 'Carteirinha de Carla Teste' })
    const shown = await within(view).findByRole('region', { name: 'Carteirinha de Central' })
    expect(within(shown).getByText('2291 4060')).toBeInTheDocument()
    expect(within(shown).getByText('CT')).toBeInTheDocument()
    expect(within(shown).getByRole('img', { name: /QR code/ })).toHaveAttribute(
      'src',
      '/api/libraries/2/members/5/card/qr.svg?n=22914060',
    )
    expect(within(view).getByRole('link', { name: 'Baixar PDF para imprimir' })).toHaveAttribute(
      'href',
      '/api/libraries/2/members/5/card/pdf/',
    )
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    await user.click(screen.getByRole('button', { name: 'Gerar novo número' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/param de funcionar na hora/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Gerar novo número' }))
    expect(await screen.findByText(/Novo número: 6307 2148/)).toBeInTheDocument()
    expect(await screen.findByText(/carteirinha 6307 2148/)).toBeInTheDocument()
  })
})
