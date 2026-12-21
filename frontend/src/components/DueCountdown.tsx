import { Group, Paper, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { daysUntil, dueLevel, shortDate, type Level } from '../utils/dates'
import { AlertIcon, CheckCircleIcon, ClockIcon } from './icons'

// Sage (3+ days), honey (1-2 days), brick (today or late). Icon and text carry the
// meaning too, never color alone.
const LEVELS: Record<Level, { color: string; Icon: typeof CheckCircleIcon }> = {
  ok: { color: 'green', Icon: CheckCircleIcon },
  soon: { color: 'yellow', Icon: ClockIcon },
  urgent: { color: 'red', Icon: AlertIcon },
}

/** How long until a loan is due (or a request must be picked up), as a colored strip. */
export function DueCountdown({
  date,
  kind = 'due',
  compact = false,
}: {
  date: string
  kind?: 'due' | 'pickup'
  compact?: boolean
}) {
  const { t, i18n } = useTranslation()
  const days = daysUntil(date)
  const level = dueLevel(days)
  const { color, Icon } = LEVELS[level]
  const prefix = kind === 'due' ? 'countdown.due' : 'countdown.pickup'
  const label =
    days < 0
      ? t(`${prefix}Late`, { count: -days })
      : days === 0
        ? t(`${prefix}Today`)
        : days === 1
          ? t(`${prefix}Tomorrow`)
          : t(`${prefix}InDays`, { count: days })

  return (
    <Paper
      radius="md"
      px="sm"
      py={compact ? 4 : 8}
      bg={`var(--mantine-color-${color}-light)`}
      style={{ borderLeft: `4px solid var(--mantine-color-${color}-filled)` }}
      data-level={level}
    >
      <Group gap={8} wrap="nowrap">
        <Text c={`var(--mantine-color-${color}-light-color)`} lh={0} className={level === 'urgent' ? 'hub-pulse' : undefined} span>
          <Icon size={compact ? 16 : 20} />
        </Text>
        <div>
          <Text fw={800} size={compact ? 'xs' : 'sm'} c={`var(--mantine-color-${color}-light-color)`} lh={1.2}>
            {label}
          </Text>
          {!compact && (
            <Text size="xs" c="dimmed">
              {t(kind === 'due' ? 'countdown.dueOn' : 'countdown.pickupBy', {
                date: shortDate(date, i18n.resolvedLanguage ?? 'pt-BR'),
              })}
            </Text>
          )}
        </div>
      </Group>
    </Paper>
  )
}
