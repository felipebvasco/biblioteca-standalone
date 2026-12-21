import { Select } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { useActiveContext } from '../auth/useActiveContext'
import { useContextLabel } from './contextLabel'

/** Header selector for "which library and role am I using now". Hidden with one option. */
export function ContextSwitcher() {
  const { t } = useTranslation()
  const { contexts, active, setActive } = useActiveContext()
  const label = useContextLabel()

  if (contexts.length < 2) return null
  return (
    <Select
      aria-label={t('contexts.label')}
      size="xs"
      w={{ base: 160, sm: 260 }}
      allowDeselect={false}
      value={active.id}
      onChange={(id) => id && setActive(id)}
      data={contexts.map((c) => ({ value: c.id, label: label(c) }))}
      comboboxProps={{ withinPortal: true }}
    />
  )
}
