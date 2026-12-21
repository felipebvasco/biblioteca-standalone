import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import {
  LIBRARY,
  MARIA,
  mockApi,
  renderWithProviders,
  requestBody,
  staffUser,
} from '../test/render'
import { palette } from '../utils/palette'

const HEALTH = { body: { status: 'ok', database: 'ok' } }
const HUB_LOOK = { name: 'Central', primary_color: null, palette: null, logo_url: null }
const BLUE_LOOK = {
  name: 'Central de Campinas',
  primary_color: '#2F5D8A',
  palette: palette('#2F5D8A'),
  logo_url: '/api/library/logo/?v=1',
}

const manager = () => staffUser('manager')

/** The library's public page, with its look (the header and colors follow it). */
const library = (branding: object = HUB_LOOK) => ({ body: { ...LIBRARY, branding } })

const ADMIN = {
  ...HUB_LOOK,
  display_name: '',
  registered_name: 'Central',
}

describe('Identidade visual', () => {
  it('previews a color, warns when it is adjusted and saves name and color', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/branding/': { body: ADMIN },
      'PUT /api/library/branding/': {
        body: { ...ADMIN, display_name: 'Central de Campinas', primary_color: '#F2D35B' },
      },
    })
    renderWithProviders(<App />, { route: '/staff/settings?tab=branding' })

    expect(await screen.findByText('Nome e logo')).toBeInTheDocument()
    const save = screen.getByRole('button', { name: 'Salvar identidade' })
    expect(save).toBeDisabled()
    // Nothing of its own yet: nothing to reset.
    expect(screen.getByRole('button', { name: 'Voltar ao padrão do Hub' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Amarelo claro' }))
    expect(screen.getByRole('button', { name: 'Amarelo claro' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(screen.getByText(/clara demais para texto branco/)).toBeInTheDocument()
    expect(screen.getByText('Texto branco no botão (modo claro)').parentElement).toHaveTextContent(
      /· passa$/,
    )

    await user.type(
      screen.getByRole('textbox', { name: 'Nome de exibição' }),
      'Central de Campinas',
    )
    await user.click(save)
    expect(await screen.findByText('Identidade visual salva.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PUT /api/library/branding/')).toEqual({
      display_name: 'Central de Campinas',
      primary_color: '#F2D35B',
    })
  })

  it('blocks saving an invalid color and drops the error once a valid one is picked', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/branding/': { body: ADMIN },
    })
    renderWithProviders(<App />, { route: '/staff/settings?tab=branding' })
    const hex = await screen.findByRole('textbox', { name: 'Cor (hex)' })
    await user.clear(hex)
    await user.type(hex, '#123')
    await user.tab()
    expect(screen.getByText('Use uma cor no formato #2F5D8A.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Salvar identidade' })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: 'Azul' }))
    expect(screen.queryByText('Use uma cor no formato #2F5D8A.')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Salvar identidade' })).toBeEnabled()
  })

  it('refuses SVG and large logos before sending them', async () => {
    const user = userEvent.setup({ applyAccept: false })
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/branding/': { body: ADMIN },
    })
    const { container } = renderWithProviders(<App />, {
      route: '/staff/settings?tab=branding',
    })
    await screen.findByText('Nome e logo')
    const input = container.ownerDocument.querySelector('input[type="file"]') as HTMLInputElement

    await user.upload(input, new File(['<svg/>'], 'logo.svg', { type: 'image/svg+xml' }))
    expect(await screen.findByText(/SVG não é aceito/, { selector: '[role=alert] *' })).toBeTruthy()

    const big = new File([new Uint8Array(1024 * 1024 + 1)], 'logo.png', { type: 'image/png' })
    await user.upload(input, big)
    expect(await screen.findByText('Envie uma imagem de até 1 MB.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('uploads a logo and resets only the color after confirming', async () => {
    const user = userEvent.setup()
    const saved = { ...ADMIN, ...BLUE_LOOK, display_name: 'Central de Campinas' }
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/': library(BLUE_LOOK),
      'GET /api/library/branding/': { body: saved },
      'POST /api/library/branding/logo/': { body: saved },
      'PUT /api/library/branding/': { body: { ...saved, primary_color: null, palette: null } },
    })
    const { container } = renderWithProviders(<App />, {
      route: '/staff/settings?tab=branding',
    })
    await screen.findByText('Nome e logo')
    const input = container.ownerDocument.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['x'], 'logo.png', { type: 'image/png' }))
    expect(await screen.findByText('Logo atualizado.')).toBeInTheDocument()
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === 'POST')!
    expect(((init!.body as FormData).get('logo') as File).name).toBe('logo.png')

    await user.click(screen.getByRole('button', { name: 'Voltar ao padrão do Hub' }))
    const dialog = await screen.findByRole('dialog', { name: 'Voltar à identidade do Hub?' })
    await user.click(within(dialog).getByRole('button', { name: 'Voltar ao padrão do Hub' }))
    expect(await screen.findByText('Identidade visual salva.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PUT /api/library/branding/')).toEqual({
      display_name: 'Central de Campinas',
      primary_color: '',
    })
  })

  it("paints the app with the active library's color and logo", async () => {
    mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/': library(BLUE_LOOK),
      'GET /api/health/': HEALTH,
    })
    const { container } = renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByRole('link', { name: 'Central de Campinas' })).toBeInTheDocument()
    const style = container.ownerDocument.querySelector('style[data-library-brand]')
    expect(style?.textContent).toContain('--mantine-color-hub-filled: #2F5D8A;')
    // The platform is still named at the bottom.
    expect(screen.getAllByText('Hub dos Livros').length).toBeGreaterThan(0)
  })

  it('keeps the Hub look for a library without branding', async () => {
    mockApi({ 'GET /api/auth/me/': { body: manager() }, 'GET /api/health/': HEALTH })
    const { container } = renderWithProviders(<App />, { route: '/' })
    expect(await screen.findByRole('link', { name: 'Hub dos Livros' })).toBeInTheDocument()
    expect(container.ownerDocument.querySelector('style[data-library-brand]')).toBeNull()
  })

  it('hides the branding tab content from workers (route guard)', async () => {
    const worker = staffUser('worker')
    mockApi({ 'GET /api/auth/me/': { body: worker }, 'GET /api/health/': HEALTH })
    renderWithProviders(<App />, { route: '/staff/settings?tab=branding' })
    expect(await screen.findByText('Página não encontrada')).toBeInTheDocument()
    expect(screen.queryByText('Nome e logo')).not.toBeInTheDocument()
  })

  it('resets only the color, keeping the saved name even while another is being typed', async () => {
    const user = userEvent.setup()
    const saved = { ...ADMIN, ...BLUE_LOOK, display_name: 'Central de Campinas', logo_url: null }
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/': library({ ...BLUE_LOOK, logo_url: null }),
      'GET /api/library/branding/': { body: saved },
      'PUT /api/library/branding/': { body: { ...saved, primary_color: null, palette: null } },
    })
    renderWithProviders(<App />, { route: '/staff/settings?tab=branding' })
    const nameBox = await screen.findByRole('textbox', { name: 'Nome de exibição' })
    await user.clear(nameBox)
    await user.type(nameBox, 'Outro nome')
    await user.click(screen.getByRole('button', { name: 'Voltar ao padrão do Hub' }))
    const dialog = await screen.findByRole('dialog', { name: 'Voltar à identidade do Hub?' })
    await user.click(within(dialog).getByRole('button', { name: 'Voltar ao padrão do Hub' }))
    await screen.findByText('Identidade visual salva.')
    expect(requestBody(fetchMock, 'PUT /api/library/branding/')).toEqual({
      display_name: 'Central de Campinas',
      primary_color: '',
    })
  })

  it('keeps unsaved edits when a logo is uploaded', async () => {
    const user = userEvent.setup()
    let logo: string | null = null
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/branding/': () => ({ body: { ...ADMIN, logo_url: logo } }),
      'POST /api/library/branding/logo/': () => {
        logo = '/api/library/logo/?v=1'
        return { body: { ...ADMIN, logo_url: logo } }
      },
      'PUT /api/library/branding/': { body: ADMIN },
    })
    const { container } = renderWithProviders(<App />, {
      route: '/staff/settings?tab=branding',
    })
    await user.type(await screen.findByRole('textbox', { name: 'Nome de exibição' }), 'Nova')
    await user.click(screen.getByRole('button', { name: 'Verde' }))
    const input = container.ownerDocument.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['x'], 'logo.png', { type: 'image/png' }))
    await screen.findByText('Logo atualizado.')
    await screen.findByRole('button', { name: 'Trocar logo' })
    expect(screen.getByRole('textbox', { name: 'Nome de exibição' })).toHaveValue('Nova')
    await user.click(screen.getByRole('button', { name: 'Salvar identidade' }))
    await screen.findByText('Identidade visual salva.')
    expect(requestBody(fetchMock, 'PUT /api/library/branding/')).toEqual({
      display_name: 'Nova',
      primary_color: '#3B7A57',
    })
  })

  it('choosing the Hub rose goes back to no color of its own', async () => {
    const user = userEvent.setup()
    const saved = { ...ADMIN, ...BLUE_LOOK, display_name: '', logo_url: null }
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/': library(BLUE_LOOK),
      'GET /api/library/branding/': { body: saved },
      'PUT /api/library/branding/': { body: ADMIN },
    })
    renderWithProviders(<App />, { route: '/staff/settings?tab=branding' })
    await user.click(await screen.findByRole('button', { name: 'Rosa do Hub' }))
    await user.click(screen.getByRole('button', { name: 'Salvar identidade' }))
    await screen.findByText('Identidade visual salva.')
    expect(requestBody(fetchMock, 'PUT /api/library/branding/')).toEqual({
      display_name: '',
      primary_color: '',
    })
  })

  it('refuses an invalid hex and shows server field errors', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: manager() },
      'GET /api/library/branding/': { body: ADMIN },
      'PUT /api/library/branding/': {
        status: 400,
        body: { display_name: ['Nome inválido.'] },
      },
    })
    renderWithProviders(<App />, { route: '/staff/settings?tab=branding' })
    const hex = await screen.findByRole('textbox', { name: 'Cor (hex)' })
    await user.clear(hex)
    await user.type(hex, '#12')
    expect(await screen.findByText('Use uma cor no formato #2F5D8A.')).toBeInTheDocument()
    await user.clear(hex)
    await user.type(hex, '#123456')
    await user.type(screen.getByRole('textbox', { name: 'Nome de exibição' }), 'X')
    await user.click(screen.getByRole('button', { name: 'Salvar identidade' }))
    expect(await screen.findByText('Nome inválido.')).toBeInTheDocument()
  })

  it('a member sees the library mark with initials when there is a color but no logo', async () => {
    const look = { ...BLUE_LOOK, logo_url: null }
    mockApi({
      'GET /api/auth/me/': { body: MARIA },
      'GET /api/library/': library(look),
      'GET /api/health/': HEALTH,
    })
    const { container } = renderWithProviders(<App />, { route: '/' })
    const mark = await screen.findByRole('link', { name: 'Central de Campinas' })
    expect(within(mark).getByText('CC')).toBeInTheDocument()
    expect(container.ownerDocument.querySelector('style[data-library-brand]')).not.toBeNull()
  })
})
