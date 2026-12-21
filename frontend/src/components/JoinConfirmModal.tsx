import {
  Alert,
  Button,
  Checkbox,
  Group,
  Loader,
  Modal,
  ScrollArea,
  Stack,
  Text,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { librariesApi, type JoinResult } from '../api/libraries'
import { privacyApi } from '../api/privacy'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { DpoContact } from './DpoContact'
import { Markdown } from './Markdown'

interface Props {
  libraryId: number | null
  libraryName: string
  /** The button's label: "Tornar-se membro" or "Pedir para entrar". */
  label: string
  onClose: () => void
  /** After the API accepted: `result` is the pending request (ages 15-17), else undefined. */
  onJoined: (result: JoinResult | undefined) => void | Promise<void>
  onError: (message: string) => void
}

/**
 * Confirms joining a library. When the library has its own privacy policy, it is shown
 * (with its data protection officer) and must be accepted: joining records the acceptance.
 */
export function JoinConfirmModal({
  libraryId,
  libraryName,
  label,
  onClose,
  onJoined,
  onError,
}: Props) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [agreed, setAgreed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [changed, setChanged] = useState(false)
  // The version the server refused as outdated: kept disabled until the new one has loaded.
  const [outdated, setOutdated] = useState<number | null>(null)
  const {
    data: privacy,
    error,
    reload,
  } = useApiData(
    () => (libraryId === null ? Promise.resolve(null) : privacyApi.info(libraryId)),
    `join-privacy/${libraryId ?? ''}`,
  )
  const loaded = privacy !== null && privacy.library.id === libraryId
  const policy = loaded ? privacy.policy : null
  const ready = loaded && (outdated === null || policy?.version !== outdated)
  // An error left over from another library's modal does not count.
  const failed = error !== null && !loaded

  function close() {
    setAgreed(false)
    setChanged(false)
    setOutdated(null)
    onClose()
  }

  async function join() {
    if (libraryId === null) return
    setBusy(true)
    try {
      const result = await librariesApi.join(libraryId, policy?.version)
      setAgreed(false)
      setChanged(false)
      await onJoined(result)
    } catch (err) {
      if (err instanceof ApiError && err.code === 'policy_required') {
        // A new version came out while the person was reading: show it.
        setAgreed(false)
        setChanged(true)
        setOutdated(policy?.version ?? null)
        reload()
      } else {
        onError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal opened={libraryId !== null} onClose={close} title={label} size={policy ? 'lg' : 'md'}>
      <Stack>
        <Text>{t('join.confirm', { name: libraryName })}</Text>
        <Text size="sm" c="dimmed">
          {t(user?.is_minor ? 'join.confirmMinor' : 'join.confirmAdult')}
        </Text>
        {failed ? (
          <Alert color="red">
            <Stack gap="xs" align="flex-start">
              {t('privacy.loadError')}
              <Button size="xs" variant="light" onClick={reload}>
                {t('privacy.retry')}
              </Button>
            </Stack>
          </Alert>
        ) : !ready ? (
          <Loader size="sm" />
        ) : (
          policy && (
            <Stack gap="xs">
              {changed && <Alert color="yellow">{t('privacy.join.changed')}</Alert>}
              <Text fw={700}>{t('privacy.join.policyTitle', { version: policy.version })}</Text>
              <Text size="sm" c="dimmed">
                {t('privacy.join.policyHint')}
              </Text>
              <ScrollArea.Autosize
                mah={260}
                type="auto"
                p="sm"
                style={{
                  border: '1px solid var(--hub-input-border)',
                  borderRadius: 'var(--mantine-radius-md)',
                }}
              >
                <Markdown>{policy.content}</Markdown>
              </ScrollArea.Autosize>
              {privacy.dpo && <DpoContact dpo={privacy.dpo} compact />}
              <Checkbox
                checked={agreed}
                onChange={(e) => setAgreed(e.currentTarget.checked)}
                label={t('privacy.join.accept')}
              />
            </Stack>
          )
        )}
        <Group justify="flex-end">
          <Button variant="default" onClick={close}>
            {t('common.cancel')}
          </Button>
          <Button
            loading={busy}
            disabled={!ready || (policy !== null && !agreed)}
            onClick={() => void join()}
          >
            {label}
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
