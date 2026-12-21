import { useTranslation } from 'react-i18next'

import type { AppContext } from '../auth/contexts'

/** Human label for a context, e.g. "Biblioteca Central · Funcionário". */
export function useContextLabel() {
  const { t } = useTranslation()
  return (context: AppContext): string => {
    switch (context.kind) {
      case 'platform':
        return t('contexts.platform')
      case 'staff':
        return `${context.libraryName} · ${t(`roles.${context.role}`)}`
      case 'member':
        return `${context.libraryName} · ${t('roles.member')}`
      case 'visitor':
        return t('contexts.visitor')
    }
  }
}
