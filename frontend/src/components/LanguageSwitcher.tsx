import { SegmentedControl } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { authApi } from '../api/auth'
import { useAuth } from '../auth/useAuth'
import { SUPPORTED_LANGUAGES, type SupportedLanguage } from '../i18n'
import { emailLanguage } from '../utils/language'

const LABELS: Record<SupportedLanguage, string> = {
  'pt-BR': 'PT-BR',
  en: 'EN',
}

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const current = SUPPORTED_LANGUAGES.find((lng) => i18n.resolvedLanguage === lng) ?? 'pt-BR'

  return (
    <SegmentedControl
      aria-label={t('language.label')}
      size="xs"
      value={current}
      onChange={(lng) => {
        void i18n.changeLanguage(lng)
        // Logged in: emails follow the language too.
        if (user) authApi.updatePreferences({ language: emailLanguage(lng) }).catch(() => undefined)
      }}
      data={SUPPORTED_LANGUAGES.map((lng) => ({ value: lng, label: LABELS[lng] }))}
    />
  )
}
