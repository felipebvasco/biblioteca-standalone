import { Alert, Anchor, Button, Card, Group, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { DOCUMENT_PATHS, legalApi } from '../api/legal'
import { useAuth } from '../auth/useAuth'
import { PublicLayout } from '../layout/AppLayout'
import { AuthCard } from './AuthCard'
import { Markdown } from './Markdown'

/**
 * Shown instead of the app while the user has not accepted the current Terms of Use
 * and Privacy Policy. Someone who accepted an earlier version sees only what changed.
 */
export function ConsentGate({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const { user, refresh, logout } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const pending = user?.pending_documents ?? []
  if (pending.length === 0) return children

  async function handleAccept() {
    setBusy(true)
    setError(null)
    try {
      await legalApi.accept(pending.map((doc) => doc.id))
      await refresh()
    } catch (err) {
      // documents_changed: a newer version appeared meanwhile; reload what to show.
      if (err instanceof ApiError && err.code === 'documents_changed') await refresh()
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setBusy(false)
    }
  }

  async function handleLogout() {
    await logout()
    await navigate('/login')
  }

  const onlyUpdates = pending.every((doc) => !doc.first_acceptance)

  return (
    <PublicLayout>
      <AuthCard
      title={t(onlyUpdates ? 'legal.gate.updatedTitle' : 'legal.gate.firstTitle')}
      subtitle={t(onlyUpdates ? 'legal.gate.updatedText' : 'legal.gate.firstText')}
      size="sm"
    >
      {error && <Alert color="red">{error}</Alert>}
      {pending.map((doc) => (
        <Card key={doc.id} withBorder>
          <Stack gap="xs">
            <Title order={4}>
              {t('legal.gate.docTitle', { title: doc.title, version: doc.version })}
            </Title>
            {doc.first_acceptance || !doc.changes ? (
              <Text size="sm">{t('legal.gate.readFull')}</Text>
            ) : (
              <>
                <Text size="sm" fw={500}>
                  {t('legal.gate.whatChanged')}
                </Text>
                <Markdown>{doc.changes}</Markdown>
              </>
            )}
            <Anchor href={DOCUMENT_PATHS[doc.kind]} target="_blank" rel="noreferrer" size="sm">
              {t('legal.gate.openFull', { title: doc.title })}
            </Anchor>
          </Stack>
        </Card>
      ))}
      <Group justify="space-between">
        <Button variant="subtle" color="gray" onClick={() => void handleLogout()}>
          {t('legal.gate.decline')}
        </Button>
        <Button loading={busy} onClick={() => void handleAccept()}>
          {t('legal.gate.accept')}
        </Button>
      </Group>
      </AuthCard>
    </PublicLayout>
  )
}
