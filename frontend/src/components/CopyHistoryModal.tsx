import { Badge, Group, Loader, Modal, Stack, Text, Timeline } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { formatRegistration, type Copy } from '../api/catalog'
import { loansApi } from '../api/loans'
import { useApiData } from '../hooks/useApiData'

const COLORS: Record<string, string> = { good: 'green', damaged: 'red', repair: 'yellow', lost: 'dark' }

/** Every condition the copy was found in: registration, each pickup and return, staff edits. */
export function CopyHistoryModal({
  libraryId,
  copy,
  onClose,
}: {
  libraryId: number
  copy: Copy
  onClose: () => void
}) {
  const { t, i18n } = useTranslation()
  const { data: entries } = useApiData(
    () => loansApi.copyHistory(libraryId, copy.id),
    `${libraryId}/${copy.id}`,
  )
  const language = i18n.resolvedLanguage ?? 'pt-BR'

  return (
    <Modal
      opened
      onClose={onClose}
      title={t('copyHistory.title', { number: formatRegistration(copy.registration_number) })}
    >
      {entries === null ? (
        <Loader size="sm" />
      ) : (
        <Timeline active={entries.length} bulletSize={14} lineWidth={2}>
          {entries.map((entry) => {
            const changed = entry.previous && entry.previous !== entry.condition
            return (
              <Timeline.Item
                key={entry.id}
                color={COLORS[entry.condition]}
                title={
                  <Group gap={6}>
                    <Text fw={700} size="sm">
                      {t(`copyHistory.source.${entry.source}`)}
                    </Text>
                    {changed && (
                      <Badge size="xs" color="red" variant="light">
                        {t('copyHistory.changed')}
                      </Badge>
                    )}
                  </Group>
                }
              >
                <Stack gap={2}>
                  <Text size="sm">
                    {changed
                      ? `${t(`catalog.condition.${entry.previous}`)} → ${t(`catalog.condition.${entry.condition}`)}`
                      : t(`catalog.condition.${entry.condition}`)}
                  </Text>
                  {entry.member && (
                    <Text size="xs" c="dimmed">
                      {t('copyHistory.loanOf', { name: entry.member })}
                    </Text>
                  )}
                  {entry.notes && (
                    <Text size="xs" fs="italic">
                      “{entry.notes}”
                    </Text>
                  )}
                  <Text size="xs" c="dimmed">
                    {new Date(entry.created_at).toLocaleString(language, {
                      dateStyle: 'short',
                      timeStyle: 'short',
                    })}
                    {entry.changed_by && ` · ${entry.changed_by}`}
                  </Text>
                </Stack>
              </Timeline.Item>
            )
          })}
        </Timeline>
      )}
    </Modal>
  )
}
