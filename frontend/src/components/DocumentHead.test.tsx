import { screen, waitFor } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { LIBRARY, MARIA, mockApi, NOT_LOGGED_IN, renderWithProviders } from '../test/render'
import { faviconFor, pageTitleKey } from '../utils/documentHead'

const PALETTE = {
  shades: Array.from({ length: 10 }, (_, i) => `#00000${i}`),
  light: 6,
  dark: 4,
  adjusted: false,
}

function icon(): HTMLLinkElement | null {
  return document.head.querySelector('link[rel="icon"]')
}

describe('the browser tab follows the library', () => {
  it('titles each page "Page · Library" and shows the library in the header', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN })
    renderWithProviders(<App />, { route: '/login' })
    await waitFor(() => expect(document.title).toBe('Entrar · Biblioteca Central'))
    // No logo and no color: the library's name and initials still lead the header.
    expect(screen.getByRole('link', { name: 'Biblioteca Central' })).toBeInTheDocument()
    // The software is always credited at the bottom.
    expect(screen.getByText('Hub dos Livros')).toBeInTheDocument()
    expect(icon()?.getAttribute('href')).toBe('/favicon.svg')
  })

  it('names the tab after the consent screen while it covers the page', async () => {
    mockApi({
      'GET /api/auth/me/': {
        body: {
          ...MARIA,
          pending_documents: [
            {
              id: 1,
              kind: 'terms',
              version: 1,
              title: 'Termos de Uso',
              changes: '',
              first_acceptance: true,
            },
          ],
        },
      },
    })
    renderWithProviders(<App />, { route: '/' })
    await waitFor(() =>
      expect(document.title).toBe('Termos de Uso e Política de Privacidade · Biblioteca Central'),
    )
  })

  it('uses the logo as the tab icon', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'GET /api/library/': {
        body: {
          ...LIBRARY,
          branding: {
            ...LIBRARY.branding,
            logo_url: '/api/library/logo/?v=3',
            favicon_url: '/api/library/favicon.png?v=3',
          },
        },
      },
    })
    renderWithProviders(<App />, { route: '/register' })
    await waitFor(() =>
      expect(icon()?.getAttribute('href')).toBe('/api/library/favicon.png?v=3&size=32'),
    )
    expect(document.head.querySelector('link[rel="apple-touch-icon"]')?.getAttribute('href')).toBe(
      '/api/library/favicon.png?v=3&size=180',
    )
    expect(document.title).toBe('Criar conta · Biblioteca Central')
  })
})

describe('document head helpers', () => {
  it('names the routes', () => {
    expect(pageTitleKey('/catalog/12')).toBe('nav.catalog')
    expect(pageTitleKey('/staff/dashboard')).toBe('nav.dashboard')
    expect(pageTitleKey('/library/privacy')).toBe('nav.myPrivacy')
    expect(pageTitleKey('/nowhere')).toBeNull()
  })

  it('draws the initials on the library color when there is no logo', () => {
    const base = { ...LIBRARY.branding, primary_color: '#2F5D8A', palette: PALETTE }
    const { href, type } = faviconFor(base)
    expect(type).toBe('image/svg+xml')
    const svg = decodeURIComponent(href.replace('data:image/svg+xml,', ''))
    expect(svg).toContain('fill="#000006"')
    expect(svg).toContain('>BC</text>')
    expect(faviconFor(null).href).toBe('/favicon.svg')
  })
})
