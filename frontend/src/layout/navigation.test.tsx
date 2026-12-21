import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import type { User } from '../api/auth'
import type { AppContext } from '../auth/contexts'
import { MARIA, mockApi, renderWithProviders, staffUser } from '../test/render'
import { activeItemFor, navItemsFor } from './navigation'

const HEALTH = { body: { status: 'ok', database: 'ok' } }

function renderAs(user: Partial<User>, route = '/') {
  mockApi({
    'GET /api/auth/me/': { body: { ...MARIA, ...user } },
    'GET /api/health/': HEALTH,
    'GET /api/loans/': { body: [] },
    'GET /api/reservations/': { body: [] },
  })
  renderWithProviders(<App />, { route })
}

async function menuLinks() {
  const nav = await screen.findByRole('navigation', { name: 'Menu' })
  return within(nav)
    .getAllByRole('link')
    .map((link) => link.textContent)
}

const MEMBER_MENU = [
  'Início',
  'Acervo',
  'Meus empréstimos',
  'Carteirinha',
  'Minha biblioteca',
  'Meus dados (LGPD)',
  'Meu perfil',
  'Preferências',
]

const WORKER_MENU = [
  'Início',
  'Acervo',
  'Balcão',
  'Empréstimos',
  'Filas',
  'Membros',
  'Multas',
  'Aprovações',
  'Meu perfil',
  'Preferências',
]

describe('role-based navigation', () => {
  it('a member sees their loans, card and library; no view switcher', async () => {
    renderAs({})
    expect(await menuLinks()).toEqual(MEMBER_MENU)
    expect(screen.queryByLabelText('Acessar como')).not.toBeInTheDocument()
  })

  it('someone waiting for approval sees the catalog and the library, not loans', async () => {
    renderAs({ membership: { status: 'pending', rejection_reason: null } })
    expect(await menuLinks()).toEqual([
      'Início',
      'Acervo',
      'Minha biblioteca',
      'Meus dados (LGPD)',
      'Meu perfil',
      'Preferências',
    ])
    expect(await screen.findByText('Aguardando aprovação')).toBeInTheDocument()
  })

  it('staff see approvals with the number of pending requests', async () => {
    renderAs(staffUser('worker', { member: false, pending: 2 }))
    expect(await menuLinks()).toEqual(
      WORKER_MENU.map((label) => (label === 'Aprovações' ? 'Aprovações2' : label)),
    )
    const nav = screen.getByRole('navigation', { name: 'Menu' })
    expect(within(nav).getByLabelText('2 pendentes')).toBeInTheDocument()
    // The home page shortcut shows the same count.
    expect(screen.getByRole('link', { name: /Aprovações.*Pedidos de menores/ })).toBeInTheDocument()
  })

  it('an owner also sees the team, library data and legal documents', async () => {
    renderAs(staffUser('owner', { member: false }))
    expect(await menuLinks()).toEqual([
      'Início',
      'Acervo',
      'Balcão',
      'Empréstimos',
      'Filas',
      'Membros',
      'Multas',
      'Aprovações',
      'Painel',
      'Auditoria',
      'LGPD',
      'Configurações',
      'Equipe',
      'Dados da biblioteca',
      'Documentos legais',
      'Meu perfil',
      'Preferências',
    ])
  })

  it('staff who are members switch between the staff view and their member area', async () => {
    renderAs(staffUser('worker'))
    expect(await menuLinks()).toEqual(WORKER_MENU)
    const switcher = screen.getByRole('combobox', { name: 'Acessar como' })
    expect(switcher).toHaveValue('Área da equipe · Funcionário')

    await userEvent.click(switcher)
    await userEvent.click(await screen.findByText('Minha área de membro'))

    expect(await menuLinks()).toEqual(MEMBER_MENU)
    expect(localStorage.getItem('activeContext')).toBe('member')
  })

  it('restores the saved view', async () => {
    localStorage.setItem('activeContext', 'member')
    renderAs(staffUser('worker'))
    expect(await menuLinks()).toEqual(MEMBER_MENU)
  })

  it('blocks the team page for someone who is not an owner', async () => {
    renderAs(staffUser('manager'), '/staff/team')
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
  })

  it('blocks staff pages for members', async () => {
    renderAs({}, '/staff/circulation')
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
  })
})

describe('activeItemFor', () => {
  const items = navItemsFor({ kind: 'member', id: 'member' })

  it('lights up the deepest matching item', () => {
    expect(activeItemFor(items, '/catalog/7')).toBe('/catalog')
    expect(activeItemFor(items, '/library')).toBe('/library')
    expect(activeItemFor(items, '/library/privacy')).toBe('/library/privacy')
    expect(activeItemFor(items, '/staff/catalog/new')).toBe('/catalog')
    expect(activeItemFor(items, '/magazines/3')).toBe('/catalog')
    expect(activeItemFor(items, '/staff/magazines/3/edit')).toBe('/catalog')
    expect(activeItemFor(items, '/')).toBe('/')
  })
})

describe('home shortcut cards', () => {
  const contexts: AppContext[] = [
    {
      kind: 'staff',
      id: 'staff',
      role: 'owner',
      pendingRequests: 0,
      openPrivacyRequests: 0,
    },
    { kind: 'member', id: 'member' },
    { kind: 'account', id: 'account' },
  ]

  it.each(['pt-BR', 'en'])('every menu item has a card description in %s', async (lang) => {
    const { default: i18n } = await import('../i18n')
    for (const context of contexts) {
      for (const item of navItemsFor(context)) {
        if (item.to === '/') continue
        const key = `home.cards.${item.labelKey.replace('nav.', '')}`
        expect(i18n.exists(key, { lng: lang }), `${key} (${lang})`).toBe(true)
      }
    }
  })
})
