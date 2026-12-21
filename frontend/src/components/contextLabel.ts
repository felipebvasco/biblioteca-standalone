import { useTranslation } from 'react-i18next'

import type { AppContext } from '../auth/contexts'

/** Human label for a view, e.g. "Área da equipe · Funcionário" or "Minha área de membro". */
export function useContextLabel() {
  const { t } = useTranslation()
  return (context: AppContext): string => {
    switch (context.kind) {
      case 'staff':
        return `${t('contexts.staff')} · ${t(`roles.${context.role}`)}`
      case 'member':
        return t('contexts.member')
      case 'account':
        return t('contexts.account')
    }
  }
}
