import { Alert, Stack, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { librariesApi } from '../api/libraries'
import { useAuth } from '../auth/useAuth'
import { useLibrary } from '../auth/useLibrary'
import { useApiData } from '../hooks/useApiData'
import { fullDate } from '../utils/dates'

/** Banner when the library blocked the person (members only). */
export function MyBlocks() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const { library } = useLibrary()
  const isMember = user?.membership.status === 'member'
  const { data } = useApiData(
    () => (isMember ? librariesApi.myBlocks() : Promise.resolve([])),
    `${user?.id}/${isMember}`,
  )
  const blocks = data ?? []
  if (blocks.length === 0) return null
  const name = library?.branding.name ?? ''
  return (
    <Stack gap="xs">
      {blocks.map((block) => (
        <Alert
          key={block.id}
          color="red"
          title={
            block.ends_on
              ? t('blocks.myTitleUntil', {
                  library: name,
                  date: fullDate(block.ends_on, i18n.language),
                })
              : t('blocks.myTitle', { library: name })
          }
        >
          <Text size="sm">{t('blocks.reason', { reason: block.reason })}</Text>
          <Text size="sm">{t('blocks.myEffect')}</Text>
        </Alert>
      ))}
    </Stack>
  )
}
