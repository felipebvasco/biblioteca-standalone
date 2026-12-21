import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  SegmentedControl,
  Stack,
  Switch,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import {
  scheduleApi,
  type LibrarySchedule,
  type SpecialDayImpact,
  type UpcomingDay,
  type WeekdayHours,
} from '../api/libraries'
import { useApiData } from '../hooks/useApiData'
import { fullDate, shortDate, todayIso } from '../utils/dates'
import { dayRangeLabel, weekdayName } from '../utils/hours'

const DEFAULT_OPENS = '08:00'
const DEFAULT_CLOSES = '18:00'

function errorText(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return (
      Object.values(error.fieldErrors)[0] ??
      (error.message.startsWith('Request') ? fallback : error.message)
    )
  }
  return fallback
}

/** Settings: weekly hours, national holidays (closed or opened with own hours) and the
 * library's own closed days or special hours. Owners and managers only. */
export function OpeningHoursSection({ libraryId }: { libraryId: number }) {
  const { data, reload } = useApiData(() => scheduleApi.get(libraryId), `schedule-${libraryId}`)
  if (!data) return <Loader />
  return (
    <Grid gap="lg">
      <Grid.Col span={{ base: 12, md: 6 }}>
        <WeeklyHours
          key={JSON.stringify(data.weekly)}
          libraryId={libraryId}
          schedule={data}
          onSaved={reload}
        />
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 6 }}>
        <SpecialDays libraryId={libraryId} schedule={data} onChanged={reload} />
      </Grid.Col>
    </Grid>
  )
}

function WeeklyHours({
  libraryId,
  schedule,
  onSaved,
}: {
  libraryId: number
  schedule: LibrarySchedule
  onSaved: () => void
}) {
  const { t, i18n } = useTranslation()
  const [days, setDays] = useState<WeekdayHours[]>(schedule.weekly)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function update(weekday: number, change: Partial<WeekdayHours>) {
    setDays((current) => current.map((d) => (d.weekday === weekday ? { ...d, ...change } : d)))
  }

  async function save() {
    setSaving(true)
    setError(null)
    try {
      await scheduleApi.saveWeek(libraryId, days)
      notifications.show({ color: 'green', message: t('hours.saved') })
      onSaved()
    } catch (err) {
      setError(errorText(err, t('errors.unexpected')))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card h="100%">
      <Stack gap="xs">
        <Title order={4}>{t('hours.weekly')}</Title>
        <Text size="sm" c="dimmed">
          {t('hours.weeklyHint')}
        </Text>
        {days.map((day) => {
          const name = weekdayName(day.weekday, i18n.language)
          const open = day.opens !== null
          return (
            <Group key={day.weekday} gap="sm" wrap="nowrap" py={4}>
              <Text fw={700} w={110} size="sm">
                {name}
              </Text>
              <Switch
                aria-label={t('hours.opensOn', { day: name.toLowerCase() })}
                checked={open}
                onChange={(e) =>
                  update(
                    day.weekday,
                    e.currentTarget.checked
                      ? { opens: DEFAULT_OPENS, closes: DEFAULT_CLOSES }
                      : { opens: null, closes: null },
                  )
                }
              />
              {open ? (
                <Group gap={6} wrap="nowrap">
                  <TextInput
                    type="time"
                    size="xs"
                    aria-label={t('hours.opensAt', { day: name })}
                    value={day.opens ?? ''}
                    onChange={(e) =>
                      update(day.weekday, {
                        opens: e.currentTarget.value || null,
                      })
                    }
                  />
                  <Text size="sm">{t('hours.until')}</Text>
                  <TextInput
                    type="time"
                    size="xs"
                    aria-label={t('hours.closesAt', { day: name })}
                    value={day.closes ?? ''}
                    onChange={(e) =>
                      update(day.weekday, {
                        closes: e.currentTarget.value || null,
                      })
                    }
                  />
                </Group>
              ) : (
                <Text size="sm" c="dimmed">
                  {t('hours.closed')}
                </Text>
              )}
            </Group>
          )
        })}
        {error && <Alert color="red">{error}</Alert>}
        <Group justify="flex-end">
          <Button onClick={save} loading={saving}>
            {t('hours.save')}
          </Button>
        </Group>
      </Stack>
    </Card>
  )
}

function SpecialDays({
  libraryId,
  schedule,
  onChanged,
}: {
  libraryId: number
  schedule: LibrarySchedule
  onChanged: () => void
}) {
  const { t } = useTranslation()
  const national = schedule.upcoming.filter((d) => d.kind === 'national')
  const own = schedule.upcoming.filter((d) => d.kind === 'library')
  const [adding, setAdding] = useState(false)

  return (
    <Card h="100%">
      <Stack gap="xs">
        <Title order={4}>{t('hours.special')}</Title>
        <Text size="sm" c="dimmed">
          {t('hours.specialHint')}
        </Text>
        <Title order={5} mt="xs">
          {t('hours.national')}
        </Title>
        {national.map((day) => (
          <HolidayRow
            key={`${day.date}-${day.id}-${day.opens}-${day.closes}`}
            libraryId={libraryId}
            day={day}
            onChanged={onChanged}
          />
        ))}
        <Title order={5} mt="sm">
          {t('hours.ownDays')}
        </Title>
        {own.length === 0 && (
          <Text size="sm" c="dimmed">
            {t('hours.noOwnDays')}
          </Text>
        )}
        {own.map((day) => (
          <OwnDayRow key={day.id} libraryId={libraryId} day={day} onChanged={onChanged} />
        ))}
        {adding ? (
          <AddDayForm
            libraryId={libraryId}
            onDone={(added) => {
              setAdding(false)
              if (added) onChanged()
            }}
          />
        ) : (
          <Button variant="light" onClick={() => setAdding(true)} mt="xs">
            {t('hours.addDay')}
          </Button>
        )}
        <Text size="xs" c="dimmed" mt="xs">
          {t('hours.onlyLater')}
        </Text>
      </Stack>
    </Card>
  )
}

/** A national holiday: closed by default; "Abrir neste dia" opens it with its own hours. */
function HolidayRow({
  libraryId,
  day,
  onChanged,
}: {
  libraryId: number
  day: UpcomingDay
  onChanged: () => void
}) {
  const { t, i18n } = useTranslation()
  const [opens, setOpens] = useState(day.opens ?? '')
  const [closes, setCloses] = useState(day.closes ?? '')
  const [busy, setBusy] = useState(false)

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    try {
      await action()
      onChanged()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: errorText(err, t('errors.unexpected')),
      })
      setOpens(day.opens ?? '')
      setCloses(day.closes ?? '')
    } finally {
      setBusy(false)
    }
  }

  const open = day.id !== null
  function saveTimes() {
    if (!open || !opens || !closes || (opens === day.opens && closes === day.closes)) return
    void run(() => scheduleApi.updateDay(libraryId, day.id!, { opens, closes }))
  }

  return (
    <Group
      justify="space-between"
      wrap="wrap"
      gap="xs"
      py={4}
      style={{ borderBottom: '1px solid var(--mantine-color-default-border)' }}
    >
      <Stack gap={4} style={{ flex: 1 }}>
        <Group gap="xs">
          <Text fw={700} size="sm" w={90}>
            {shortDate(day.date, i18n.language)}
          </Text>
          <Text size="sm">{day.name}</Text>
          <Badge size="xs" variant="light">
            {t('hours.nationalTag')}
          </Badge>
        </Group>
        {open && (
          <Group gap={6} wrap="nowrap">
            <TextInput
              type="time"
              size="xs"
              aria-label={t('hours.opensAt', { day: day.name })}
              value={opens}
              onChange={(e) => setOpens(e.currentTarget.value)}
              onBlur={saveTimes}
            />
            <Text size="sm">{t('hours.until')}</Text>
            <TextInput
              type="time"
              size="xs"
              aria-label={t('hours.closesAt', { day: day.name })}
              value={closes}
              onChange={(e) => setCloses(e.currentTarget.value)}
              onBlur={saveTimes}
            />
          </Group>
        )}
      </Stack>
      <Button
        variant="subtle"
        size="compact-sm"
        loading={busy}
        onClick={() =>
          run(() =>
            open
              ? scheduleApi.removeDay(libraryId, day.id!)
              : scheduleApi.addDay(libraryId, {
                  date: day.date,
                  for_holiday: true,
                  opens: day.usual_opens ?? DEFAULT_OPENS,
                  closes: day.usual_closes ?? DEFAULT_CLOSES,
                }),
          )
        }
      >
        {open ? t('hours.closeOnDay') : t('hours.openOnDay')}
      </Button>
    </Group>
  )
}

function OwnDayRow({
  libraryId,
  day,
  onChanged,
}: {
  libraryId: number
  day: UpcomingDay
  onChanged: () => void
}) {
  const { t, i18n } = useTranslation()
  const [busy, setBusy] = useState(false)
  return (
    <Group
      justify="space-between"
      wrap="wrap"
      gap="xs"
      py={4}
      style={{ borderBottom: '1px solid var(--mantine-color-default-border)' }}
    >
      <Group gap="xs" style={{ flex: 1 }}>
        <Text fw={700} size="sm">
          {dayRangeLabel(day.date, day.end_date, t, i18n.language)}
        </Text>
        <Text size="sm">{day.name}</Text>
        <Badge size="xs" variant="default">
          {day.opens
            ? t('hours.specialTag', {
                hours: `${day.opens}–${day.closes}`,
              })
            : t('hours.closed')}
        </Badge>
      </Group>
      <Button
        variant="subtle"
        size="compact-sm"
        color="red"
        loading={busy}
        onClick={async () => {
          setBusy(true)
          try {
            await scheduleApi.removeDay(libraryId, day.id!)
            onChanged()
          } finally {
            setBusy(false)
          }
        }}
      >
        {t('hours.remove')}
      </Button>
    </Group>
  )
}

function AddDayForm({
  libraryId,
  onDone,
}: {
  libraryId: number
  onDone: (added: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [special, setSpecial] = useState(false)
  const [opens, setOpens] = useState('08:00')
  const [closes, setCloses] = useState('12:00')
  const [reason, setReason] = useState('')
  // The impact of closing these days, kept with the days it was asked for.
  const [impactOf, setImpactOf] = useState<{ key: string; value: SpecialDayImpact } | null>(null)
  const impactKey = special || !from ? null : `${from}|${to}`
  const impact = impactOf && impactOf.key === impactKey ? impactOf.value : null
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  // Closing days: how many returns and pickups move, and to when.
  useEffect(() => {
    if (impactKey === null) return
    let cancelled = false
    const [start, end] = impactKey.split('|')
    scheduleApi
      .impact(libraryId, start, end || undefined)
      .then((value) => !cancelled && setImpactOf({ key: impactKey, value }))
      .catch(() => undefined)
    return () => {
      cancelled = true
    }
  }, [libraryId, impactKey])

  async function add() {
    setSaving(true)
    setError(null)
    try {
      await scheduleApi.addDay(libraryId, {
        date: from,
        end_date: to || null,
        reason: reason.trim(),
        ...(special ? { opens, closes } : {}),
      })
      notifications.show({ color: 'green', message: t('hours.dayAdded') })
      onDone(true)
    } catch (err) {
      setError(errorText(err, t('errors.unexpected')))
    } finally {
      setSaving(false)
    }
  }

  const moving = impact && impact.returns + impact.pickups > 0
  return (
    <Card withBorder mt="xs">
      <Stack gap="sm">
        <Group grow>
          <TextInput
            type="date"
            label={t('hours.from')}
            min={todayIso()}
            value={from}
            onChange={(e) => setFrom(e.currentTarget.value)}
            required
          />
          <TextInput
            type="date"
            label={t('hours.to')}
            min={from || todayIso()}
            value={to}
            onChange={(e) => setTo(e.currentTarget.value)}
          />
        </Group>
        <SegmentedControl
          value={special ? 'special' : 'closed'}
          onChange={(value) => setSpecial(value === 'special')}
          data={[
            { value: 'closed', label: t('hours.closed') },
            { value: 'special', label: t('hours.specialHours') },
          ]}
          aria-label={t('hours.dayKind')}
        />
        {special && (
          <Group gap={6} wrap="nowrap">
            <TextInput
              type="time"
              size="sm"
              aria-label={t('hours.opensAtShort')}
              value={opens}
              onChange={(e) => setOpens(e.currentTarget.value)}
            />
            <Text size="sm">{t('hours.until')}</Text>
            <TextInput
              type="time"
              size="sm"
              aria-label={t('hours.closesAtShort')}
              value={closes}
              onChange={(e) => setCloses(e.currentTarget.value)}
            />
          </Group>
        )}
        <TextInput
          label={t('hours.reason')}
          placeholder={t('hours.reasonPlaceholder')}
          value={reason}
          maxLength={120}
          onChange={(e) => setReason(e.currentTarget.value)}
          required
        />
        {impact && (
          <Alert color={moving ? 'yellow' : 'gray'}>
            {moving
              ? t('hours.impact', {
                  returns: t('hours.returns', { count: impact.returns }),
                  pickups: t('hours.pickups', { count: impact.pickups }),
                  date: fullDate(impact.moves_to, i18n.language),
                })
              : t('hours.noImpact')}
          </Alert>
        )}
        {error && <Alert color="red">{error}</Alert>}
        <Group justify="flex-end">
          <Button variant="default" onClick={() => onDone(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={add} loading={saving} disabled={!from || !reason.trim()}>
            {t('hours.add')}
          </Button>
        </Group>
      </Stack>
    </Card>
  )
}
