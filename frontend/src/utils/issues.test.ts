import { describe, expect, it } from 'vitest'

import i18n from '../i18n'
import { issueLabel } from './issues'

describe('issueLabel', () => {
  it('prefixes numbers and keeps named issues as typed', async () => {
    await i18n.changeLanguage('pt-BR')
    expect(issueLabel('482', i18n.t)).toBe('Nº 482')
    expect(issueLabel('Edição especial', i18n.t)).toBe('Edição especial')
  })
})
