import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import App from '../App'
import { NOT_LOGGED_IN, mockApi, renderWithProviders, requestBody } from '../test/render'

const CURRENT_DOCUMENTS = {
  body: [
    { id: 7, kind: 'terms', version: 2, title: 'Termos de Uso', content: '', changes: '' },
    { id: 8, kind: 'privacy', version: 1, title: 'Política', content: '', changes: '' },
  ],
}

const CEP_OK = {
  body: {
    cep: '01310100',
    street: 'Avenida Paulista',
    neighborhood: 'Bela Vista',
    city: 'São Paulo',
    state: 'SP',
  },
}

async function fillForm(birthDigits = '20051990') {
  await userEvent.type(await screen.findByLabelText(/Nome completo/), 'Maria da Silva')
  await userEvent.type(screen.getByLabelText(/^CPF\W*$/), '52998224725')
  await userEvent.type(screen.getByLabelText(/Data de nascimento/), birthDigits)
  await userEvent.type(screen.getByLabelText(/^E-mail\W*$/), 'maria@example.com')
  await userEvent.type(screen.getByLabelText(/^Telefone\W*$/), '11987654321')
  await userEvent.type(screen.getByLabelText(/^CEP/), '01310100')
  await waitFor(() => expect(screen.getByLabelText(/Logradouro/)).toHaveValue('Avenida Paulista'))
  await userEvent.type(screen.getByLabelText(/Número/), '1000')
  await userEvent.type(screen.getByLabelText(/^Senha/), 'Biblioteca#2026')
  await userEvent.type(screen.getByLabelText(/Confirme a senha/), 'Biblioteca#2026')
  await userEvent.click(screen.getByRole('checkbox', { name: /Li e concordo/ }))
}

describe('RegisterPage', () => {
  it('shows validation errors when submitted empty', async () => {
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN, 'GET /api/legal/documents/': CURRENT_DOCUMENTS })
    renderWithProviders(<App />, { route: '/register' })

    const submit = await screen.findByRole('button', { name: 'Criar conta' })
    await waitFor(() => expect(submit).toBeEnabled())
    await userEvent.click(submit)

    expect(await screen.findByText('Informe seu nome completo')).toBeInTheDocument()
    expect(screen.getByText('Informe um CPF válido')).toBeInTheDocument()
    expect(screen.getByText('Informe uma data válida (DD/MM/AAAA)')).toBeInTheDocument()
    expect(screen.getByText('É preciso concordar para criar a conta')).toBeInTheDocument()
  })

  it('fills the address from the CEP and sends normalized data', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'GET /api/legal/documents/': CURRENT_DOCUMENTS,
      'GET /api/cep/01310100/': CEP_OK,
      'POST /api/auth/register/': {
        status: 201,
        body: { detail: 'Conta criada. Verifique seu e-mail para confirmar o endereço.' },
      },
    })
    renderWithProviders(<App />, { route: '/register' })

    await fillForm()
    expect(screen.getByLabelText(/Bairro/)).toHaveValue('Bela Vista')
    expect(screen.getByLabelText(/Cidade/)).toHaveValue('São Paulo')
    await userEvent.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(await screen.findByText('Quase lá!')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/auth/register/')).toEqual({
      full_name: 'Maria da Silva',
      cpf: '52998224725',
      birth_date: '1990-05-20',
      email: 'maria@example.com',
      phone: '11987654321',
      cep: '01310100',
      street: 'Avenida Paulista',
      number: '1000',
      complement: '',
      neighborhood: 'Bela Vista',
      city: 'São Paulo',
      state: 'SP',
      password: 'Biblioteca#2026',
      accepted_document_ids: [7, 8],
    })
  })

  it('shows field errors returned by the API', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'GET /api/legal/documents/': CURRENT_DOCUMENTS,
      'GET /api/cep/01310100/': CEP_OK,
      'POST /api/auth/register/': {
        status: 400,
        body: { cpf: ['Já existe uma conta com este CPF.'] },
      },
    })
    renderWithProviders(<App />, { route: '/register' })

    await fillForm()
    await userEvent.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(await screen.findByText('Já existe uma conta com este CPF.')).toBeInTheDocument()
  })

  it('lets the address be typed by hand when the CEP is not found', async () => {
    mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'GET /api/legal/documents/': CURRENT_DOCUMENTS,
      'GET /api/cep/99999999/': { status: 404, body: { code: 'cep_not_found', detail: 'x' } },
    })
    renderWithProviders(<App />, { route: '/register' })

    await userEvent.type(await screen.findByLabelText(/^CEP/), '99999999')

    expect(
      await screen.findByText('CEP não encontrado. Preencha o endereço manualmente.'),
    ).toBeInTheDocument()
  })
  it('asks for a legal guardian when the person is 15 to 17', async () => {
    const year = new Date().getFullYear() - 16
    const fetchMock = mockApi({
      'GET /api/auth/me/': NOT_LOGGED_IN,
      'GET /api/legal/documents/': CURRENT_DOCUMENTS,
      'GET /api/cep/01310100/': CEP_OK,
      'POST /api/auth/register/': { status: 201, body: { detail: 'ok' } },
    })
    renderWithProviders(<App />, { route: '/register' })

    expect(screen.queryByText('Responsável legal')).not.toBeInTheDocument()
    await fillForm(`0101${year}`)
    expect(screen.getByText('Responsável legal')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Criar conta' }))
    expect(await screen.findAllByText('Informe um CPF válido')).toHaveLength(1)

    await userEvent.type(screen.getByLabelText(/Nome completo do responsável/), 'Joana da Silva')
    await userEvent.click(screen.getByRole('combobox', { name: /Parentesco/ }))
    await userEvent.click(await screen.findByText('Mãe'))
    await userEvent.type(screen.getByLabelText(/CPF do responsável/), '15350946056')
    await userEvent.type(screen.getByLabelText(/Telefone do responsável/), '11912345678')
    await userEvent.type(screen.getByLabelText(/E-mail do responsável/), 'maria@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Criar conta' }))
    expect(
      await screen.findByText('Use o e-mail do próprio responsável, não o seu'),
    ).toBeInTheDocument()

    await userEvent.clear(screen.getByLabelText(/E-mail do responsável/))
    await userEvent.type(screen.getByLabelText(/E-mail do responsável/), 'joana@example.com')
    await userEvent.click(screen.getByRole('button', { name: 'Criar conta' }))

    expect(await screen.findByText('Quase lá!')).toBeInTheDocument()
    expect(requestBody(fetchMock, 'POST /api/auth/register/')).toMatchObject({
      birth_date: `${year}-01-01`,
      guardian: {
        full_name: 'Joana da Silva',
        cpf: '15350946056',
        phone: '11912345678',
        email: 'joana@example.com',
        relationship: 'mother',
      },
    })
    // Types a whole form plus the guardian fields: slow on CI machines.
  }, 20000)

  it('refuses people under 15', async () => {
    const year = new Date().getFullYear() - 14
    mockApi({ 'GET /api/auth/me/': NOT_LOGGED_IN, 'GET /api/legal/documents/': CURRENT_DOCUMENTS })
    renderWithProviders(<App />, { route: '/register' })

    await userEvent.type(await screen.findByLabelText(/Data de nascimento/), `0101${year}`)
    const submit = screen.getByRole('button', { name: 'Criar conta' })
    await waitFor(() => expect(submit).toBeEnabled())
    await userEvent.click(submit)

    expect(
      await screen.findByText('É preciso ter pelo menos 15 anos para se cadastrar'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Responsável legal')).not.toBeInTheDocument()
  })
})
