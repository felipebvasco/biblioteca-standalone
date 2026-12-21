import { useTranslation } from 'react-i18next'

import { authApi } from '../api/auth'
import { AuthCard } from '../components/AuthCard'
import { EmailRequestForm } from '../components/EmailRequestForm'

export function ForgotPasswordPage() {
  const { t } = useTranslation()
  return (
    <AuthCard title={t('auth.forgot.title')} subtitle={t('auth.forgot.subtitle')}>
      <EmailRequestForm
        submitLabel={t('auth.forgot.submit')}
        onSubmit={authApi.requestPasswordReset}
      />
    </AuthCard>
  )
}
