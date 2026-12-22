import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { scheduleApi, type LibrarySchedule } from '../api/libraries'
import { privacyApi } from '../api/privacy'
import { useLibrary } from '../auth/useLibrary'
import { DpoContact } from '../components/DpoContact'
import { useApiData } from '../hooks/useApiData'
import { formatCep, formatPhone } from '../utils/br'
import { shortDate } from '../utils/dates'
import { dayRangeLabel, hoursLabel, timeLabel, weekdayName } from '../utils/hours'

/** The library's contact, address, opening hours and privacy contact. */
export function LibraryInfoPage() {
  const { t } = useTranslation()
  const { library, notConfigured } = useLibrary()
  const { data: schedule } = useApiData(() => scheduleApi.get(), 'schedule')

  if (notConfigured) return <Alert color="red">{t('libraries.notAvailable')}</Alert>
  if (!library) return <Loader />

  return (
    <Stack py="md">
      <Title order={2}>{library.branding.name}</Title>
      <Grid gap="lg">
        {/* Address and privacy share a column, so neither waits for the long hours card. */}
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Stack gap="lg">
          <Card withBorder>
            <Stack gap={4}>
              <Text>
                {library.street}, {library.number}
                {library.complement ? ` - ${library.complement}` : ''}
              </Text>
              <Text>
                {library.neighborhood} - {library.city}/{library.state} - CEP{' '}
                {formatCep(library.cep)}
              </Text>
              <Text>
                {t('fields.phone')}: {formatPhone(library.phone)}
              </Text>
              <Text>
                {t('fields.email')}: {library.email}
              </Text>
            </Stack>
          </Card>
            <PrivacyCard />
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          {schedule ? <ScheduleCard schedule={schedule} /> : <Loader />}
        </Grid.Col>
      </Grid>
    </Stack>
  )
}

/** "Privacidade nesta biblioteca": its DPO, and the way to the member's requests. */
function PrivacyCard() {
  const { t } = useTranslation()
  const { data } = useApiData(() => privacyApi.info(), 'privacy-card')
  return (
    <Card withBorder>
      <Stack gap="sm" align="flex-start">
        <Title order={4}>{t('privacy.member.title')}</Title>
        {data?.dpo && <DpoContact dpo={data.dpo} compact />}
        <Text size="sm" c="dimmed">
          {t('privacy.member.cardHint')}
        </Text>
        <Button component={Link} to={'/library/privacy'} variant="light">
          {t('privacy.member.open')}
        </Button>
      </Stack>
    </Card>
  )
}

/** Monday = 0, as the API counts weekdays. */
const todayWeekday = () => (new Date().getDay() + 6) % 7

function ScheduleCard({ schedule }: { schedule: LibrarySchedule }) {
  const { t, i18n } = useTranslation()
  const language = i18n.language
  const { status } = schedule
  const [today] = useState(todayWeekday)
  const next = status.next_opening

  return (
    <Card withBorder>
      <Stack gap="sm">
        <Group
          gap="sm"
          p="sm"
          style={{
            borderRadius: 'var(--mantine-radius-md)',
            background: status.open_now
              ? 'var(--mantine-color-green-light)'
              : 'var(--mantine-color-yellow-light)',
          }}
        >
          <div>
            <Text fw={800} size="lg">
              {status.open_now ? t('hours.openNow') : t('hours.closedNow')}
            </Text>
            <Text size="sm">
              {status.open_now && status.closes_at
                ? t('hours.closesAtTime', {
                    time: timeLabel(status.closes_at, language),
                  })
                : next
                  ? t('hours.opensNext', {
                      day: shortDate(next.date, language),
                      time: timeLabel(next.opens, language),
                    })
                  : ''}
            </Text>
          </div>
        </Group>

        <Title order={4}>{t('hours.title')}</Title>
        <Table>
          <Table.Tbody>
            {schedule.weekly.map((day) => {
              const isToday = day.weekday === today
              return (
                <Table.Tr key={day.weekday} fw={isToday ? 800 : undefined}>
                  <Table.Td>
                    {weekdayName(day.weekday, language)}
                    {isToday ? ` (${t('hours.today')})` : ''}
                  </Table.Td>
                  <Table.Td ta="right">{hoursLabel(day.opens, day.closes, t, language)}</Table.Td>
                </Table.Tr>
              )
            })}
          </Table.Tbody>
        </Table>

        <Title order={4}>{t('hours.upcoming')}</Title>
        {schedule.upcoming.length === 0 ? (
          <Text size="sm" c="dimmed">
            {t('hours.noUpcoming')}
          </Text>
        ) : (
          schedule.upcoming.map((day) => (
            <Group key={`${day.kind}-${day.date}-${day.id}`} justify="space-between" gap="xs">
              <Text size="sm" fw={700}>
                {dayRangeLabel(day.date, day.end_date, t, language)}
              </Text>
              <Group gap="xs">
                <Text size="sm">{day.name}</Text>
                <Badge size="sm" variant={day.opens ? 'light' : 'default'}>
                  {hoursLabel(day.opens, day.closes, t, language)}
                </Badge>
              </Group>
            </Group>
          ))
        )}
        <Text size="xs" c="dimmed">
          {t('hours.memberNote')}
        </Text>
      </Stack>
    </Card>
  )
}
