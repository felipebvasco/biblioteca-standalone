import { Alert, Button, Group, Modal, Stack, Text, TextInput } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { catalogApi } from '../api/catalog'
import { ApiError } from '../api/client'
import { PlusIcon } from './icons'

/** Managers and owners add a genre to their library's list (books and magazines share it). */
export function NewGenreModal({
  opened,
  libraryId,
  onClose,
  onCreated,
}: {
  opened: boolean
  libraryId: number
  onClose: () => void
  onCreated: (id: number) => void
}) {
  const { t } = useTranslation()
  const [namePt, setNamePt] = useState('')
  const [nameEn, setNameEn] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  function reset() {
    setNamePt('')
    setNameEn('')
    setError(null)
  }

  function close() {
    reset()
    onClose()
  }

  async function create() {
    setBusy(true)
    setError(null)
    try {
      const genre = await catalogApi.createGenre(libraryId, {
        name_pt: namePt.trim(),
        name_en: nameEn.trim() || namePt.trim(),
      })
      reset()
      onCreated(genre.id)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (Object.values(err.fieldErrors)[0] ?? err.message)
          : t('errors.unexpected'),
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal opened={opened} onClose={close} title={t('catalog.newGenre')}>
      <Stack>
        <Text size="sm" c="dimmed">
          {t('catalog.newGenreHint')}
        </Text>
        <TextInput
          label={t('catalog.genreNamePt')}
          withAsterisk
          value={namePt}
          onChange={(e) => setNamePt(e.currentTarget.value)}
        />
        <TextInput
          label={t('catalog.genreNameEn')}
          value={nameEn}
          onChange={(e) => setNameEn(e.currentTarget.value)}
        />
        {error && <Alert color="red">{error}</Alert>}
        <Group justify="flex-end">
          <Button variant="default" onClick={close}>
            {t('common.cancel')}
          </Button>
          <Button
            leftSection={<PlusIcon />}
            loading={busy}
            disabled={!namePt.trim()}
            onClick={() => void create()}
          >
            {t('catalog.addGenre')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
