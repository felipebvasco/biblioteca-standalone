import { Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { auditApi } from '../api/audit'
import { AuditLog } from '../components/AuditLog'

/** Platform events for the platform admin; members' data never appears here. */
export function PlatformAuditPage() {
  const { t } = useTranslation()
  return (
    <Stack py="md" gap="lg">
      <div>
        <Title order={2}>{t('audit.platformTitle')}</Title>
        <Text c="dimmed" size="sm" maw={820} mt={4}>
          {t('audit.platformIntro')}
        </Text>
      </div>
      <AuditLog
        platform
        scope="platform"
        load={auditApi.platform}
        loadOptions={auditApi.platformOptions}
      />
    </Stack>
  )
}
