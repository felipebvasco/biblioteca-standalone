import { Alert, Anchor, Loader, Text } from '@mantine/core'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { authApi } from '../api/auth'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/useAuth'
import { AuthCard } from '../components/AuthCard'

type State = { status: 'loading' } | { status: 'ok' | 'error'; message: string }

/** The link sent to a new email address: opening it makes the change. */
export function ConfirmEmailPage() {
  const { t } = useTranslation()
  const { user, refresh } = useAuth()
  const [params] = useSearchParams()
  const [state, setState] = useState<State>({ status: 'loading' })
  // Tokens are single-use: send the request only once.
  const sent = useRef(false)

  useEffect(() => {
    if (sent.current) return
    sent.current = true
    authApi
      .confirmEmailChange(params.get('uid') ?? '', params.get('token') ?? '')
      .then((response) => {
        setState({ status: 'ok', message: response.detail })
        // Logged in on this browser: show the new address right away.
        refresh().catch(() => undefined)
      })
      .catch((err: unknown) =>
        setState({
          status: 'error',
          message: err instanceof ApiError ? err.message : t('errors.unexpected'),
        }),
      )
  }, [params, t, refresh])

  return (
    <AuthCard title={t('profile.confirmEmailTitle')}>
      {state.status === 'loading' ? (
        <Text>
          <Loader size="xs" mr="xs" />
          {t('auth.verify.checking')}
        </Text>
      ) : (
        <Alert color={state.status === 'ok' ? 'green' : 'red'}>{state.message}</Alert>
      )}
      {user ? (
        <Anchor component={Link} to="/profile" size="sm">
          {t('profile.backToProfile')}
        </Anchor>
      ) : (
        <Anchor component={Link} to="/login" size="sm">
          {t('auth.backToLogin')}
        </Anchor>
      )}
    </AuthCard>
  )
}
