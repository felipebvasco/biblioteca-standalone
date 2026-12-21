import { Alert, Loader } from '@mantine/core'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { fetchHealth } from '../api/health'

type State = 'checking' | 'ok' | 'error'

export function HealthStatus() {
  const { t } = useTranslation()
  const [state, setState] = useState<State>('checking')

  useEffect(() => {
    const controller = new AbortController()
    fetchHealth(controller.signal)
      .then((health) => setState(health.status === 'ok' ? 'ok' : 'error'))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          console.error(error)
          setState('error')
        }
      })
    return () => controller.abort()
  }, [])

  if (state === 'checking') {
    return (
      <Alert title={t('health.title')} icon={<Loader size="xs" />} color="gray">
        {t('health.checking')}
      </Alert>
    )
  }

  return (
    <Alert title={t('health.title')} color={state === 'ok' ? 'green' : 'red'}>
      {t(state === 'ok' ? 'health.ok' : 'health.error')}
    </Alert>
  )
}
