import { Button, FileButton, Stack } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { UploadIcon } from './icons'

interface Props {
  hasCover: boolean
  upload: (file: File) => Promise<unknown>
  remove: () => Promise<unknown>
  onChange: () => void
}

/** Upload, change or remove a cover photo (books and magazine issues). */
export function CoverActions({ hasCover, upload, remove, onChange }: Props) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    try {
      await action()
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
    <Stack gap="xs">
      <FileButton
        onChange={(file) => file && void run(() => upload(file))}
        accept="image/png,image/jpeg,image/webp"
      >
        {(props) => (
          <Button
            {...props}
            variant="light"
            size="xs"
            loading={busy}
            leftSection={<UploadIcon size={14} />}
          >
            {t(hasCover ? 'catalog.changeCover' : 'catalog.uploadCover')}
          </Button>
        )}
      </FileButton>
      {hasCover && (
        <Button
          variant="subtle"
          color="red"
          size="xs"
          onClick={() => void run(remove)}
          disabled={busy}
        >
          {t('catalog.removeCover')}
        </Button>
      )}
    </Stack>
  )
}
