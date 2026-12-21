import { Alert, Button, Collapse, Group, Modal, ScrollArea, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { privacyApi, type LibraryPolicy } from '../api/privacy'
import { useActiveContext } from '../auth/useActiveContext'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { Markdown } from './Markdown'

const LATER_KEY = 'policy-later'

/** "Agora não" lasts for the browser session, per library and version. */
function laterKey(libraryId: number, version: number) {
  return `${libraryId}:${version}`
}

function readLater(): string[] {
  try {
    return JSON.parse(sessionStorage.getItem(LATER_KEY) ?? '[]') as string[]
  } catch {
    return []
  }
}

interface ModalProps {
  libraryId: number
  libraryName: string
  policy: LibraryPolicy
  opened: boolean
  onClose: () => void
  onAccepted: () => void | Promise<void>
  /** A newer version came out meanwhile: load it (with its summary) before accepting. */
  onChanged: () => void
}

/** Shows what changed in the library's policy and records the member's acceptance. */
export function PolicyAcceptModal({
  libraryId,
  libraryName,
  policy,
  opened,
  onClose,
  onAccepted,
  onChanged,
}: ModalProps) {
  const { t } = useTranslation()
  const [reading, setReading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function accept() {
    setBusy(true)
    setError(null)
    try {
      await privacyApi.accept(libraryId, policy.version)
      notifications.show({ color: 'green', message: t('privacy.prompt.accepted') })
      await onAccepted()
    } catch (err) {
      if (err instanceof ApiError && err.code === 'policy_changed') {
        setError(t('privacy.join.changed'))
        onChanged()
      } else {
        setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      opened={opened}
      onClose={() => {
        setError(null)
        onClose()
      }}
      title={t('privacy.prompt.title')}
      size="lg"
    >
      <Stack>
        <Text size="sm" fw={700} c="dimmed">
          {libraryName}
        </Text>
        {policy.changes && (
          <Alert color="lilac" title={t('privacy.prompt.changes', { version: policy.version })}>
            <Text size="sm" style={{ whiteSpace: 'pre-line' }}>
              {policy.changes}
            </Text>
          </Alert>
        )}
        <Button
          variant="subtle"
          onClick={() => setReading((r) => !r)}
          aria-expanded={reading}
          style={{ alignSelf: 'flex-start' }}
        >
          {t(reading ? 'privacy.prompt.hide' : 'privacy.prompt.read')}
        </Button>
        <Collapse expanded={reading}>
          <ScrollArea.Autosize mah={320} type="auto">
            <Markdown>{policy.content}</Markdown>
          </ScrollArea.Autosize>
        </Collapse>
        <Text size="sm" c="dimmed">
          {t('privacy.prompt.blocked')}
        </Text>
        {error && <Alert color="red">{error}</Alert>}
        <Group justify="flex-end">
          <Button
            variant="default"
            onClick={() => {
              setError(null)
              onClose()
            }}
          >
            {t('privacy.prompt.later')}
          </Button>
          <Button loading={busy} onClick={() => void accept()}>
            {t('privacy.prompt.accept')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}

/**
 * Asks a member to accept their library's new privacy policy when that library is the
 * active context. "Agora não" hides it until the next session; until accepted, that
 * library refuses new requests, renewals and waiting lines (with the reason).
 */
export function PolicyPrompt() {
  const { active } = useActiveContext()
  const { refresh } = useAuth()
  const libraryId = active.kind === 'member' && active.policyPending ? active.libraryId : null
  const libraryName = active.kind === 'member' ? active.libraryName : ''
  const [later, setLater] = useState(readLater)
  const { data, reload } = useApiData(
    () => (libraryId === null ? Promise.resolve(null) : privacyApi.info(libraryId)),
    `policy-prompt/${libraryId ?? ''}`,
  )
  const policy = data && data.library.id === libraryId && !data.accepted_at ? data.policy : null
  if (libraryId === null || !policy || later.includes(laterKey(libraryId, policy.version))) {
    return null
  }

  function postpone() {
    if (libraryId === null || !policy) return
    const next = [...later, laterKey(libraryId, policy.version)]
    sessionStorage.setItem(LATER_KEY, JSON.stringify(next))
    setLater(next)
  }

  return (
    <PolicyAcceptModal
      libraryId={libraryId}
      libraryName={libraryName}
      policy={policy}
      opened
      onClose={postpone}
      onAccepted={refresh}
      onChanged={reload}
    />
  )
}
