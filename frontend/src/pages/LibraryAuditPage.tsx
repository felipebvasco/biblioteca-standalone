import { Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { auditApi } from '../api/audit'
import { useLibrary } from '../auth/useLibrary'
import { AuditLog } from '../components/AuditLog'

/** The library's audit log, for its owners and managers. Opening it is recorded too. */
export function LibraryAuditPage() {
  const { t } = useTranslation()
  const { library } = useLibrary()
  const libraryName = library?.branding.name

  return (
    <Stack py="md" gap="lg">
      <div>
        <Text c="dimmed" fw={700} fz="sm">
          {libraryName}
        </Text>
        <Title order={2}>{t('audit.title')}</Title>
        <Text c="dimmed" size="sm" maw={760} mt={4}>
          {t('audit.intro')}
        </Text>
      </div>
      <AuditLog
        scope="library"
        load={(filters) => auditApi.library(filters)}
        loadOptions={() => auditApi.libraryOptions()}
      />
      <Text c="dimmed" size="xs">
        {t('audit.footnote')}
      </Text>
    </Stack>
  )
}
