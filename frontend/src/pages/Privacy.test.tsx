import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import type { StaffDataRequest, StaffDataRequestDetail } from '../api/privacy'
import type { StaffRole } from '../api/auth'
import {
  MARIA,
  mockApi,
  privacyInfo,
  renderWithProviders,
  requestBody,
  staffUser,
} from '../test/render'

const staff = (role: StaffRole, open = 0) => staffUser(role, { privacy: open })
const MEMBER = MARIA
const DPO_PANEL = {
  dpo: null,
  policy_version: 2,
  accepted_by: 4,
  members: 5,
  can_edit: true,
}

const ROW: StaffDataRequest = {
  id: 9,
  member: { id: 5, name: 'Carla Teste', card: '48210937' },
  kind: 'correction',
  kind_label: 'Correção de dados',
  status: 'received',
  status_label: 'Recebido',
  created_at: '2026-12-03T10:00:00-03:00',
  due_on: '2026-12-18',
  days_left: 2,
  closed_at: null,
}
const DETAIL: StaffDataRequestDetail = {
  ...ROW,
  description: 'Meu telefone está errado',
  draft_answer: '',
  answer: '',
  closed_by: null,
  updates: [
    {
      status: 'received',
      status_label: 'Recebido',
      created_at: '2026-12-03T10:00:00-03:00',
      by: 'Carla Teste',
    },
  ],
}
const LIST = {
  body: {
    count: 1,
    next: null,
    previous: null,
    results: [ROW],
    counts: { open: 1, due: 1, closed: 0, all: 1 },
  },
}

describe('LGPD panel (staff)', () => {
  it('shows the badge, lists requests and answers one', async () => {
    const user = userEvent.setup()
    let answered = false
    const fetchMock = mockApi({
      'GET /api/auth/me/': () => ({ body: staff('manager', answered ? 0 : 1) }),
      'GET /api/library/privacy/manage/requests/?status=open&page=1': LIST,
      'GET /api/library/privacy/manage/requests/9/': { body: DETAIL },
      'POST /api/library/privacy/manage/requests/9/status/': () => {
        answered = true
        return {
          body: {
            ...DETAIL,
            status: 'answered',
            status_label: 'Respondido',
            days_left: null,
            closed_at: '2026-12-15T10:00:00-03:00',
            closed_by: 'Maria da Silva',
            answer: 'Corrigimos o telefone.',
          },
        }
      },
    })
    renderWithProviders(<App />, { route: '/staff/privacy' })

    expect(await screen.findByRole('link', { name: /LGPD\s*1/ })).toBeInTheDocument()
    expect(await screen.findByRole('radio', { name: 'Em aberto · 1' })).toBeInTheDocument()
    expect(screen.getByText('Faltam 2 dias')).toBeInTheDocument()
    expect(screen.getByText('4821 0937')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Carla Teste/ }))
    expect(await screen.findByText('Meu telefone está errado')).toBeInTheDocument()

    // Answering needs a text.
    await user.click(screen.getByRole('combobox', { name: 'Nova situação' }))
    await user.click(await screen.findByRole('option', { name: 'Respondido', hidden: true }))
    await user.click(screen.getByRole('button', { name: 'Enviar resposta' }))
    expect(await screen.findByText('Escreva a resposta ao membro.')).toBeInTheDocument()

    await user.type(
      screen.getByRole('textbox', { name: /Resposta ao membro/ }),
      'Corrigimos o telefone.',
    )
    await user.click(screen.getByRole('button', { name: 'Enviar resposta' }))
    expect(await screen.findByText('Resposta enviada por Maria da Silva')).toBeInTheDocument()
    expect(
      requestBody(fetchMock, 'POST /api/library/privacy/manage/requests/9/status/'),
    ).toEqual({ status: 'answered', answer: 'Corrigimos o telefone.' })
  })

  it('keeps the typed text as a draft when moving to review; refusing needs a reason', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: staff('manager', 1) },
      'GET /api/library/privacy/manage/requests/?status=open&page=1': LIST,
      'GET /api/library/privacy/manage/requests/?status=due&page=1': LIST,
      'GET /api/library/privacy/manage/requests/9/': { body: DETAIL },
      'PATCH /api/library/privacy/manage/requests/9/': {
        body: { ...DETAIL, draft_answer: 'Vou verificar' },
      },
      'POST /api/library/privacy/manage/requests/9/status/': {
        body: {
          ...DETAIL,
          status: 'in_review',
          status_label: 'Em análise',
          draft_answer: 'Vou verificar',
        },
      },
    })
    renderWithProviders(<App />, { route: '/staff/privacy' })

    await user.click(await screen.findByText(/^Vencendo/))
    await screen.findByText('Faltam 2 dias')
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('status=due&page=1'))).toBe(
      true,
    )

    await user.click(screen.getByRole('button', { name: /Carla Teste/ }))
    await screen.findByText('Meu telefone está errado')
    // Refusing without a reason is caught before sending.
    await user.click(screen.getByRole('combobox', { name: 'Nova situação' }))
    await user.click(await screen.findByRole('option', { name: 'Recusado', hidden: true }))
    await user.click(screen.getByRole('button', { name: 'Recusar pedido' }))
    expect(
      await screen.findByText('Explique ao membro por que o pedido foi recusado.'),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('combobox', { name: 'Nova situação' }))
    await user.click(await screen.findByRole('option', { name: 'Em análise', hidden: true }))
    await user.type(screen.getByRole('textbox', { name: /Resposta ao membro/ }), 'Vou verificar')
    await user.click(screen.getByRole('button', { name: 'Começar análise' }))
    expect(await screen.findByText(/Pedido atualizado/)).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PATCH /api/library/privacy/manage/requests/9/')).toEqual({
      draft_answer: 'Vou verificar',
    })
    expect(
      requestBody(fetchMock, 'POST /api/library/privacy/manage/requests/9/status/'),
    ).toEqual({ status: 'in_review', answer: '' })
    expect(screen.getByRole('textbox', { name: /Resposta ao membro/ })).toHaveValue('Vou verificar')
  })

  it("shows no answer form on the manager's own request", async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: staff('manager', 1) },
      'GET /api/library/privacy/manage/requests/?status=open&page=1': LIST,
      'GET /api/library/privacy/manage/requests/9/': {
        body: { ...DETAIL, member: { id: MARIA.id, name: 'Maria da Silva', card: null } },
      },
    })
    renderWithProviders(<App />, { route: '/staff/privacy' })
    await user.click(await screen.findByRole('button', { name: /Carla Teste/ }))
    expect(await screen.findByText(/Este pedido é seu/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Enviar resposta' })).not.toBeInTheDocument()
  })

  it('managers see the DPO and how many members accepted the policy, without editing', async () => {
    const user = userEvent.setup()
    mockApi({
      'GET /api/auth/me/': { body: staff('manager') },
      'GET /api/library/privacy/manage/requests/?status=open&page=1': LIST,
      'GET /api/library/privacy/manage/dpo/': {
        body: {
          ...DPO_PANEL,
          dpo: { name: 'Fernanda Rocha', email: 'dpo@example.com', phone: '' },
          can_edit: false,
        },
      },
    })
    renderWithProviders(<App />, { route: '/staff/privacy' })

    expect(screen.queryByRole('tab', { name: 'Política de privacidade' })).not.toBeInTheDocument()
    await user.click(await screen.findByRole('tab', { name: 'Encarregado (DPO)' }))
    expect(await screen.findByText('Fernanda Rocha')).toBeInTheDocument()
    expect(screen.getByText('Só os proprietários alteram o encarregado.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Salvar' })).not.toBeInTheDocument()
    expect(
      screen.getByText('Versão 2 em vigor: aceita por 4 de 5 membros.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('A política é publicada pelos proprietários, em Documentos legais.'),
    ).toBeInTheDocument()
  })

  it('owners save the DPO with an optional phone', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: staff('owner') },
      'GET /api/library/privacy/manage/requests/?status=open&page=1': LIST,
      'GET /api/library/privacy/manage/dpo/': { body: DPO_PANEL },
      'PUT /api/library/privacy/manage/dpo/': {
        body: { name: 'Fernanda Rocha', email: 'dpo@example.com', phone: '' },
      },
    })
    renderWithProviders(<App />, { route: '/staff/privacy' })

    await user.click(await screen.findByRole('tab', { name: 'Encarregado (DPO)' }))
    expect(await screen.findByText(/Nenhum encarregado cadastrado/)).toBeInTheDocument()
    await user.type(screen.getByRole('textbox', { name: /Nome/ }), 'Fernanda Rocha')
    await user.type(screen.getByRole('textbox', { name: /E-mail/ }), 'dpo@example.com')
    await user.click(screen.getByRole('button', { name: 'Salvar' }))
    expect(await screen.findByText('Encarregado salvo.')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'PUT /api/library/privacy/manage/dpo/')).toEqual({
      name: 'Fernanda Rocha',
      email: 'dpo@example.com',
      phone: '',
    })
  })

  it('is not open to workers', async () => {
    mockApi({ 'GET /api/auth/me/': { body: staff('worker') } })
    renderWithProviders(<App />, { route: '/staff/privacy' })
    expect(await screen.findByText(/não tem acesso|Página não encontrada/i)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /LGPD/ })).not.toBeInTheDocument()
  })
})

describe('privacy (members)', () => {
  it('sends a request; the description is optional for access', async () => {
    const user = userEvent.setup()
    const fetchMock = mockApi({
      'GET /api/auth/me/': { body: MEMBER },
      'GET /api/library/privacy/': privacyInfo({
        dpo: { name: 'Fernanda Rocha', email: 'dpo@example.com', phone: '1133334444' },
        kinds: [
          { value: 'access', label: 'Acessar meus dados', description_required: false },
          { value: 'correction', label: 'Corrigir dados', description_required: true },
        ],
        requests: [
          {
            id: 1,
            kind: 'sharing',
            kind_label: 'Saber com quem meus dados são compartilhados',
            description: 'Com quem?',
            status: 'answered',
            status_label: 'Respondido',
            created_at: '2026-11-10T10:00:00-03:00',
            due_on: '2026-11-25',
            answer: 'Com ninguém.',
            closed_at: '2026-11-20T10:00:00-03:00',
          },
        ],
      }),
      'POST /api/library/privacy/requests/': { status: 201, body: {} },
    })
    renderWithProviders(<App />, { route: '/library/privacy' })

    expect(await screen.findByText('(11) 3333-4444')).toBeInTheDocument()
    expect(screen.getByText('Com ninguém.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Política de privacidade da biblioteca' })).toHaveAttribute(
      'href',
      '/privacy',
    )

    await user.click(screen.getByRole('button', { name: 'Enviar pedido' }))
    expect(
      await screen.findByText('Escolha o tipo de pedido', {
        selector: '.mantine-InputWrapper-error',
      }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('combobox', { name: 'O que você quer?' }))
    await user.click(
      await screen.findByRole('option', { name: 'Acessar meus dados', hidden: true }),
    )
    expect(screen.getByText('Opcional para este tipo de pedido.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Enviar pedido' }))
    expect(await screen.findByText(/Pedido enviado/)).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/library/privacy/requests/')).toEqual({
      kind: 'access',
      description: '',
    })
  })
})
