import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import type { User } from '../api/auth'
import { MARIA, mockApi, renderWithProviders } from '../test/render'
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

describe('role-based navigation', () => {
  it('a visitor sees Home and Libraries', async () => {
    renderAs({})
    expect(await menuLinks()).toEqual(['Início', 'Bibliotecas', 'Meu perfil', 'Preferências'])
    expect(screen.queryByLabelText('Acessar como')).not.toBeInTheDocument()
  })

  it('staff see approvals with the number of pending requests', async () => {
    renderAs({
      staff_roles: [
        {
          library_id: 1,
          library_name: 'Central',
          role: 'worker',
          pending_requests: 2,
          open_privacy_requests: 0,
        },
      ],
    })
    expect(await menuLinks()).toEqual([
      'Início',
      'Acervo',
      'Balcão',
      'Empréstimos',
      'Filas',
      'Membros',
      'Multas',
      'Aprovações2',
      'Meu perfil',
      'Preferências',
    ])
    const nav = screen.getByRole('navigation', { name: 'Menu' })
    expect(within(nav).getByLabelText('2 pendentes')).toBeInTheDocument()
    // The home page shortcut shows the same count.
    expect(screen.getByRole('link', { name: /Aprovações.*Pedidos de menores/ })).toBeInTheDocument()
  })

  it('an owner sees the staff page; a worker does not', async () => {
    renderAs({
      staff_roles: [
        {
          library_id: 1,
          library_name: 'Central',
          role: 'owner',
          pending_requests: 0,
          open_privacy_requests: 0,
        },
        {
          library_id: 2,
          library_name: 'Bairro',
          role: 'worker',
          pending_requests: 0,
          open_privacy_requests: 0,
        },
      ],
    })
    expect(await menuLinks()).toEqual([
      'Início',
      'Acervo',
      'Balcão',
      'Empréstimos',
      'Filas',
      'Membros',
      'Multas',
      'Aprovações',
      'Equipe',
      'Painel',
      'Auditoria',
      'LGPD',
      'Configurações',
      'Meu perfil',
      'Preferências',
    ])

    await userEvent.click(screen.getByRole('combobox', { name: 'Acessar como' }))
    await userEvent.click(await screen.findByText('Bairro · Funcionário'))

    expect(await menuLinks()).toEqual([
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
    ])
    expect(localStorage.getItem('activeContext')).toBe('staff:2')
  })

  it('the platform admin sees library management', async () => {
    renderAs({ is_platform_admin: true })
    expect(await menuLinks()).toEqual([
      'Início',
      'Gerenciar bibliotecas',
      'Termos e privacidade',
      'Auditoria',
      'Meu perfil',
      'Preferências',
    ])
  })

  it('restores the saved context', async () => {
    localStorage.setItem('activeContext', 'member:3')
    renderAs({
      staff_roles: [
        {
          library_id: 1,
          library_name: 'Central',
          role: 'worker',
          pending_requests: 0,
          open_privacy_requests: 0,
        },
      ],
      memberships: [{ library_id: 3, library_name: 'Leitura', policy_pending: false }],
    })
    expect(await menuLinks()).toEqual([
      'Início',
      'Acervo',
      'Meus empréstimos',
      'Carteirinha',
      'Minha biblioteca',
      'Bibliotecas',
      'Meu perfil',
      'Preferências',
    ])
  })

  it('blocks the staff page for someone who is not owner there', async () => {
    renderAs(
      {
        staff_roles: [
          {
            library_id: 1,
            library_name: 'Central',
            role: 'manager',
            pending_requests: 0,
            open_privacy_requests: 0,
          },
        ],
      },
      '/library/1/staff',
    )
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
  })
})

describe('activeItemFor', () => {
  const items = navItemsFor({
    kind: 'member',
    id: 'member:2',
    libraryId: 2,
    libraryName: 'Central',
    policyPending: false,
    branding: null,
  })

  it('lights up the deepest matching item', () => {
    expect(activeItemFor(items, '/libraries/2/catalog/7')).toBe('/libraries/2/catalog')
    expect(activeItemFor(items, '/libraries/2')).toBe('/libraries/2')
    expect(activeItemFor(items, '/library/2/catalog/new')).toBe('/libraries/2/catalog')
    expect(activeItemFor(items, '/libraries/2/magazines/3')).toBe('/libraries/2/catalog')
    expect(activeItemFor(items, '/library/2/magazines/3/edit')).toBe('/libraries/2/catalog')
    expect(activeItemFor(items, '/')).toBe('/')
  })
})

describe('home shortcut cards', () => {
  const contexts = [
    { kind: 'platform', id: 'platform' },
    {
      kind: 'staff',
      id: 'staff:1',
      libraryId: 1,
      libraryName: 'C',
      role: 'owner',
      pendingRequests: 0,
      openPrivacyRequests: 0,
      branding: null,
    },
    {
      kind: 'member',
      id: 'member:1',
      libraryId: 1,
      libraryName: 'C',
      policyPending: false,
      branding: null,
    },
    { kind: 'visitor', id: 'visitor' },
  ] as const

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
