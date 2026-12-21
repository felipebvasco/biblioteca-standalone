import { afterEach, describe, expect, it } from 'vitest'

import i18n from './i18n'

describe('plurals', () => {
  afterEach(() => i18n.changeLanguage('pt-BR'))

  it('uses the plural for 0 in Portuguese ("0 itens", not "0 item")', () => {
    const t = i18n.getFixedT('pt-BR')
    expect(t('rules.items', { count: 0 })).toBe('0 itens')
    expect(t('rules.items', { count: 1 })).toBe('1 item')
    expect(t('rules.items', { count: 2 })).toBe('2 itens')
  })

  it('keeps the special texts written for zero', () => {
    expect(i18n.getFixedT('pt-BR')('rules.renewals', { count: 0 })).toBe('sem renovação')
  })

  it('leaves English as it was', () => {
    const t = i18n.getFixedT('en')
    expect(t('rules.items', { count: 0 })).toBe('0 items')
    expect(t('rules.items', { count: 1 })).toBe('1 item')
  })
})
