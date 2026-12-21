import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'

import en from './locales/en.json'
import ptBR from './locales/pt-BR.json'

export const SUPPORTED_LANGUAGES = ['pt-BR', 'en'] as const
export type SupportedLanguage = (typeof SUPPORTED_LANGUAGES)[number]

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: {
      'pt-BR': { translation: ptBR },
      en: { translation: en },
    },
    fallbackLng: 'pt-BR',
    supportedLngs: SUPPORTED_LANGUAGES,
    detection: {
      order: ['localStorage', 'navigator'],
      caches: ['localStorage'],
      lookupLocalStorage: 'language',
      // Map browser variants such as "pt", "pt-PT" or "en-US" to a supported language.
      convertDetectedLanguage: (lng) => (lng.toLowerCase().startsWith('en') ? 'en' : 'pt-BR'),
    },
    interpolation: { escapeValue: false },
  })

// The browser's Portuguese plural rule treats 0 as singular ("0 item"); the app writes
// "0 itens", "0 dias", so 0 takes the plural form in pt-BR.
const pluralResolver = i18n.services.pluralResolver
const getSuffix = pluralResolver.getSuffix.bind(pluralResolver)
pluralResolver.getSuffix = (code: string, count: number, options: { ordinal?: boolean } = {}) =>
  count === 0 && !options.ordinal && code.toLowerCase().startsWith('pt')
    ? getSuffix(code, 2, options)
    : getSuffix(code, count, options)

i18n.on('languageChanged', (lng) => {
  document.documentElement.lang = lng
})

export default i18n
