import { Alert, Button, Stack, Text } from '@mantine/core'
import { Component, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

function LoadError() {
  const { t } = useTranslation()
  return (
    <Alert color="red" title={t('pageLoadError.title')} my="md">
      <Stack gap="sm" align="flex-start">
        <Text size="sm">{t('pageLoadError.text')}</Text>
        <Button size="xs" onClick={() => window.location.reload()}>
          {t('pageLoadError.reload')}
        </Button>
      </Stack>
    </Alert>
  )
}

/**
 * Around a page loaded on demand: if its file cannot be loaded (typically a tab left open
 * across an update, whose old file is gone), offer a reload instead of a blank app.
 */
export class PageLoadBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    return this.state.failed ? <LoadError /> : this.props.children
  }
}
