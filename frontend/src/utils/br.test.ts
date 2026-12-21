import { describe, expect, it } from 'vitest'

import {
  formatCep,
  formatCnpj,
  formatCpf,
  formatDate,
  formatPhone,
  isValidCpf,
  onlyDigits,
  parseBrDate,
} from './br'

describe('Brazilian formats', () => {
  it('strips non-digits', () => {
    expect(onlyDigits('529.982.247-25')).toBe('52998224725')
  })

  it('formats CPF while typing', () => {
    expect(formatCpf('529')).toBe('529')
    expect(formatCpf('5299822')).toBe('529.982.2')
    expect(formatCpf('52998224725')).toBe('529.982.247-25')
    expect(formatCpf('5299822472599')).toBe('529.982.247-25')
  })

  it('formats numeric and alphanumeric CNPJ', () => {
    expect(formatCnpj('11222333000181')).toBe('11.222.333/0001-81')
    expect(formatCnpj('12abc34501de35')).toBe('12.ABC.345/01DE-35')
  })

  it('formats CEP', () => {
    expect(formatCep('01310100')).toBe('01310-100')
  })

  it('formats landline and mobile phones', () => {
    expect(formatPhone('1133334444')).toBe('(11) 3333-4444')
    expect(formatPhone('11987654321')).toBe('(11) 98765-4321')
  })

  it('formats and parses dates', () => {
    expect(formatDate('20051990')).toBe('20/05/1990')
    expect(parseBrDate('20/05/1990')).toBe('1990-05-20')
    expect(parseBrDate('31/02/1990')).toBeNull()
    expect(parseBrDate('2/5/1990')).toBeNull()
  })

  it('validates CPF check digits', () => {
    expect(isValidCpf('529.982.247-25')).toBe(true)
    expect(isValidCpf('529.982.247-24')).toBe(false)
    expect(isValidCpf('111.111.111-11')).toBe(false)
    expect(isValidCpf('123')).toBe(false)
  })
})
