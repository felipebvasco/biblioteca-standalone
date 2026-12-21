import { Alert, Anchor, Loader, Text } from '@mantine/core'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { authApi } from '../api/auth'
import { ApiError } from '../api/client'
import { AuthCard } from '../components/AuthCard'

type State = { status: 'loading' } | { status: 'ok' | 'error'; message: string }

export function VerifyEmailPage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const [state, setState] = useState<State>({ status: 'loading' })
  // Tokens are single-use: make sure the request is sent only once.
  const sent = useRef(false)

  useEffect(() => {
    if (sent.current) return
    sent.current = true
    const uid = params.get('uid') ?? ''
    const token = params.get('token') ?? ''
    authApi
      .verifyEmail(uid, token)
      .then((response) => setState({ status: 'ok', message: response.detail }))
      .catch((err: unknown) =>
        setState({
          status: 'error',
          message: err instanceof ApiError ? err.message : t('errors.unexpected'),
        }),
      )
  }, [params, t])

  return (
    <AuthCard title={t('auth.verify.title')}>
      {state.status === 'loading' ? (
        <Text>
          <Loader size="xs" mr="xs" />
          {t('auth.verify.checking')}
        </Text>
      ) : (
        <Alert color={state.status === 'ok' ? 'green' : 'red'}>{state.message}</Alert>
      )}
      {state.status === 'error' && (
        <Anchor component={Link} to="/resend-verification" size="sm">
          {t('auth.verify.resend')}
        </Anchor>
      )}
      <Anchor component={Link} to="/login" size="sm">
        {t('auth.backToLogin')}
      </Anchor>
    </AuthCard>
  )
}
