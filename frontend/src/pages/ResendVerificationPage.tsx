import { useTranslation } from 'react-i18next'

import { authApi } from '../api/auth'
import { AuthCard } from '../components/AuthCard'
import { EmailRequestForm } from '../components/EmailRequestForm'

export function ResendVerificationPage() {
  const { t } = useTranslation()
  return (
    <AuthCard title={t('auth.resend.title')} subtitle={t('auth.resend.subtitle')}>
      <EmailRequestForm
        submitLabel={t('auth.resend.submit')}
        onSubmit={authApi.resendVerification}
      />
    </AuthCard>
  )
}
