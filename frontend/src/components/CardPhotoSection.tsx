import { Alert, Button, Card, Checkbox, FileInput, Group, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { cardsApi } from '../api/cards'
import { ApiError } from '../api/client'

/** The member adds, replaces or removes the optional photo of all their cards. */
export function CardPhotoSection({
  hasPhoto,
  isMinor,
  onChange,
}: {
  hasPhoto: boolean
  isMinor: boolean
  onChange: () => void
}) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState<{ photo?: string; consent?: string }>({})
  const [busy, setBusy] = useState(false)

  async function save() {
    if (!file) {
      setError({ photo: t('card.photoRequired') })
      return
    }
    if (!consent) {
      setError({ consent: t('card.consentRequired') })
      return
    }
    setBusy(true)
    try {
      await cardsApi.uploadPhoto(file, consent)
      notifications.show({ color: 'green', message: t('card.photoSaved') })
      setFile(null)
      setConsent(false)
      setError({})
      onChange()
    } catch (err) {
      const message = err instanceof ApiError ? err.message : t('errors.unexpected')
      setError(
        err instanceof ApiError && err.code === 'consent_required'
          ? { consent: message }
          : { photo: message },
      )
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    setBusy(true)
    try {
      await cardsApi.removePhoto()
      notifications.show({ color: 'green', message: t('card.photoRemoved') })
      onChange()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card maw={520}>
      <Stack gap="sm">
        <Text fw={800}>{hasPhoto ? t('card.photoChangeTitle') : t('card.photoAddTitle')}</Text>
        <Text size="sm" c="dimmed">
          {t('card.photoHelp')}
        </Text>
        <FileInput
          label={t('card.photoFile')}
          placeholder={t('card.photoPlaceholder')}
          accept="image/jpeg,image/png,image/webp"
          value={file}
          onChange={(value) => {
            setFile(value)
            setError({})
          }}
          error={error.photo}
          clearable
        />
        <Checkbox
          label={t('card.consent')}
          checked={consent}
          onChange={(e) => {
            setConsent(e.currentTarget.checked)
            setError({})
          }}
          error={error.consent}
        />
        {isMinor && (
          <Alert color="lilac" radius="md">
            {t('card.minorNote')}
          </Alert>
        )}
        <Group>
          <Button onClick={() => void save()} loading={busy}>
            {t('card.savePhoto')}
          </Button>
          {hasPhoto && (
            <Button variant="outline" color="red" onClick={() => void remove()} disabled={busy}>
              {t('card.removePhoto')}
            </Button>
          )}
        </Group>
      </Stack>
    </Card>
  )
}
