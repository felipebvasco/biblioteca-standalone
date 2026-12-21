import { Anchor, Stack, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { Dpo } from '../api/privacy'
import { formatPhone } from '../utils/br'

/** The library's data protection officer ("encarregado"), as members see it. */
export function DpoContact({ dpo, compact = false }: { dpo: Dpo; compact?: boolean }) {
  const { t } = useTranslation()
  return (
    <Stack gap={2}>
      <Text size={compact ? 'sm' : 'md'} fw={700}>
        {t('privacy.dpo.title')}
      </Text>
      <Text size="sm">{dpo.name}</Text>
      <Anchor size="sm" href={`mailto:${dpo.email}`}>
        {dpo.email}
      </Anchor>
      {dpo.phone && <Text size="sm">{formatPhone(dpo.phone)}</Text>}
    </Stack>
  )
}
