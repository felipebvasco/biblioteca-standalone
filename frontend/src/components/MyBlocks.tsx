import { Alert, Stack, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { librariesApi } from '../api/libraries'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { fullDate } from '../utils/dates'

/** Banners for the libraries that blocked the person (all, or only `libraryId`). */
export function MyBlocks({ libraryId }: { libraryId?: number }) {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const isMember = libraryId === undefined || user?.memberships.some((m) => m.library_id === libraryId)
  const { data } = useApiData(
    () => (user && isMember ? librariesApi.myBlocks() : Promise.resolve([])),
    `${user?.id}/${isMember}`,
  )
  const blocks = (data ?? []).filter((b) => libraryId === undefined || b.library_id === libraryId)
  if (blocks.length === 0) return null
  return (
    <Stack gap="xs">
      {blocks.map((block) => (
        <Alert
          key={block.id}
          color="red"
          title={
            block.ends_on
              ? t('blocks.myTitleUntil', {
                  library: block.library_name,
                  date: fullDate(block.ends_on, i18n.language),
                })
              : t('blocks.myTitle', { library: block.library_name })
          }
        >
          <Text size="sm">{t('blocks.reason', { reason: block.reason })}</Text>
          <Text size="sm">{t('blocks.myEffect')}</Text>
        </Alert>
      ))}
    </Stack>
  )
}
