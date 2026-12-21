import { Alert, Chip, Group, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { LocalOnlyImpact } from '../api/catalog'
import { loansApi } from '../api/loans'
import { useApiData } from '../hooks/useApiData'
import { fullRule } from '../utils/loanRules'

/**
 * The loan rule of a book or magazine title: the library's general rule or a profile.
 * `value` is the profile id as text, '' for the general rule.
 */
export function RuleProfilePicker({
  libraryId,
  value,
  savedValue,
  impact,
  kind,
  onChange,
}: {
  libraryId: number
  value: string
  /** The rule saved now, to warn only when the change makes the item reading-only. */
  savedValue: string
  impact?: LocalOnlyImpact
  kind: 'book' | 'magazine'
  onChange: (value: string) => void
}) {
  const { t } = useTranslation()
  const { data: profiles } = useApiData(() => loansApi.profiles(libraryId), `profiles-${libraryId}`)
  const { data: general } = useApiData(() => loansApi.settings(libraryId), `rules-${libraryId}`)
  if (!profiles || !general) return null

  const byId = (id: string) => profiles.find((p) => String(p.id) === id) ?? null
  const chosen = byId(value)
  const wasLocal = byId(savedValue)?.local_only ?? false
  const warn =
    chosen?.local_only && !wasLocal && impact && impact.requests + impact.lines > 0

  return (
    <Stack gap="sm">
      <Title order={4}>{t('rules.bookRule')}</Title>
      <Chip.Group value={value} onChange={(next) => onChange(String(next))}>
        <Group gap="xs">
          <Chip type="radio" value="">{t('rules.general')}</Chip>
          {profiles.map((profile) => (
            <Chip type="radio" key={profile.id} value={String(profile.id)}>
              {profile.name}
            </Chip>
          ))}
        </Group>
      </Chip.Group>
      <Text size="sm">
        <Text span fw={700}>
          {t('rules.withThisRule')}
        </Text>{' '}
        {fullRule(chosen, general, t)}
      </Text>
      {warn && (
        <Alert color="yellow">
          {t('rules.localOnlyImpact', {
            requests: t('rules.requests', { count: impact.requests }),
            lines: t('rules.lines', { count: impact.lines }),
          })}
        </Alert>
      )}
      <Text size="xs" c="dimmed">
        {t(kind === 'book' ? 'rules.appliesBook' : 'rules.appliesMagazine')}
      </Text>
    </Stack>
  )
}
