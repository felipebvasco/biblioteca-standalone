import type { EmailLanguage } from '../api/auth'
import i18n from '../i18n'

/** The app's language as the API stores it (emails are sent in it). */
export function emailLanguage(appLanguage = i18n.resolvedLanguage): EmailLanguage {
  return appLanguage === 'en' ? 'en' : 'pt-br'
}

export function appLanguage(language: EmailLanguage): 'en' | 'pt-BR' {
  return language === 'en' ? 'en' : 'pt-BR'
}
