import { Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { auditApi } from '../api/audit'
import { useAuth } from '../auth/useAuth'
import { AuditLog } from '../components/AuditLog'

/** The library's audit log, for its owners and managers. Opening it is recorded too. */
export function LibraryAuditPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const libraryId = Number(useParams().libraryId)
  const libraryName = user?.staff_roles.find((s) => s.library_id === libraryId)?.library_name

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
        scope={`library-${libraryId}`}
        load={(filters) => auditApi.library(libraryId, filters)}
        loadOptions={() => auditApi.libraryOptions(libraryId)}
      />
      <Text c="dimmed" size="xs">
        {t('audit.footnote')}
      </Text>
    </Stack>
  )
}
