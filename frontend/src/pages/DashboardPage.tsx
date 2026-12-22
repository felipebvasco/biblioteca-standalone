import '@mantine/charts/styles.css'

import { BarChart, LineChart } from '@mantine/charts'
import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Chip,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { formatRegistration } from '../api/catalog'
import { ApiError } from '../api/client'
import { type Dashboard, type PeriodChoice, type PeriodKey, reportsApi } from '../api/reports'
import { useLibrary } from '../auth/useLibrary'
import { DateField } from '../components/DateField'
import { useApiData } from '../hooks/useApiData'
import { fullDate, todayIso } from '../utils/dates'
import { brl } from '../utils/money'

const PRESETS: PeriodKey[] = ['7d', '30d', 'month', 'last_month', 'year', 'custom']
type TopKind = 'all' | 'books' | 'magazines'

/** Chart label for a bucket's first day: "15/11" (days, weeks) or "nov. 26" (months). */
function bucketLabel(iso: string, bucket: Dashboard['period']['bucket'], language: string) {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(y, m - 1, d)
  return bucket === 'month'
    ? date.toLocaleDateString(language, { month: 'short', year: '2-digit' })
    : date.toLocaleDateString(language, { day: '2-digit', month: '2-digit' })
}

function Change({ value }: { value: number | null }) {
  const { t, i18n } = useTranslation()
  if (value === null) return null
  const text = new Intl.NumberFormat(i18n.resolvedLanguage ?? 'pt-BR', {
    signDisplay: 'exceptZero',
    maximumFractionDigits: 1,
  }).format(value)
  return (
    // The -text variables keep enough contrast in both light and dark mode.
    <Text
      span
      fz="sm"
      fw={700}
      c={
        value > 0
          ? 'var(--mantine-color-green-text)'
          : value < 0
            ? 'var(--mantine-color-red-text)'
            : 'dimmed'
      }
    >
      {t('dashboard.change', { value: text })}
    </Text>
  )
}

function Stat({
  label,
  value,
  children,
}: {
  label: string
  value: string
  children?: React.ReactNode
}) {
  return (
    <Card padding="lg">
      <Text fz="sm" fw={700} c="dimmed">
        {label}
      </Text>
      <Text fz={30} fw={800} lh={1.2} mt={4}>
        {value}
      </Text>
      <Text fz="sm" c="dimmed" fw={600}>
        {children}
      </Text>
    </Card>
  )
}

/** Owners' and managers' overview of the library, with PDF and Excel exports. */
export function DashboardPage() {
  const { t, i18n } = useTranslation()
  const { library } = useLibrary()
  const libraryName = library?.branding.name
  const language = i18n.resolvedLanguage ?? 'pt-BR'

  const [preset, setPreset] = useState<PeriodKey>('30d')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  // The period actually loaded: a custom range only applies when the person clicks "Apply".
  const [choice, setChoice] = useState<PeriodChoice>({ period: '30d' })
  const [topKind, setTopKind] = useState<TopKind>('all')

  // Each answer carries the period it belongs to, so the numbers (and the export links) are
  // never those of another period while a new one loads or after it failed.
  const key = JSON.stringify([choice])
  const { data: result } = useApiData(
    () =>
      reportsApi.dashboard(choice).then(
        (report) => ({ key, report, error: null }),
        (err: unknown) => ({ key, report: null, error: err }),
      ),
    key,
  )
  const fresh = result?.key === key ? result : null
  const data = fresh?.report ?? null
  const error = fresh?.error ?? null
  // Not tied to the period: loaded once, so changing the period logs no extra data views.
  // 50 per page; each page opened is logged as a personal-data view.
  const [overduePage, setOverduePage] = useState(1)
  const { data: overdueData, error: overdueError } = useApiData(
    () => reportsApi.overdue(overduePage),
    `library|${overduePage}`,
  )
  const overdue = overdueData?.results ?? null
  const overduePages = overdueData ? Math.max(1, Math.ceil(overdueData.count / 50)) : 1

  function pickPreset(value: string) {
    const key = value as PeriodKey
    setPreset(key)
    if (key !== 'custom') setChoice({ period: key })
  }

  const loading = fresh === null
  // "Personalizado…" picked but not applied yet: nothing to export until "Aplicar".
  const ready = data !== null && preset === choice.period
  const count = (value: number) => new Intl.NumberFormat(language).format(value)
  const s = data?.summary
  const bucket = data?.period.bucket ?? 'day'
  const labels = data?.series.labels.map((iso) => bucketLabel(iso, bucket, language)) ?? []
  const series = data?.series
  const pickupData = labels.map((label, i) => ({
    label,
    current: series?.pickups[i] ?? 0,
    previous: series?.pickups_previous[i] ?? null,
  }))
  const fineData = labels.map((label, i) => ({
    label,
    counter: Number(series?.fines_counter[i] ?? 0),
    online: Number(series?.fines_online[i] ?? 0),
  }))
  const memberData = labels.map((label, i) => ({
    label,
    adults: series?.new_adults[i] ?? 0,
    minors: series?.new_minors[i] ?? 0,
  }))
  const money = (value: number | string) => brl(value, language)
  const bucketName = t(`dashboard.bucket.${bucket}`)

  return (
    <Stack py="md" gap="lg">
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <div>
          <Text c="dimmed" fw={700} fz="sm">
            {libraryName}
          </Text>
          <Title order={2}>{t('dashboard.title')}</Title>
        </div>
        {/* A disabled link still downloads: plain disabled buttons until the period is loaded. */}
        {ready ? (
          <Group gap="xs">
            <Button
              component="a"
              href={reportsApi.dashboardExportUrl(choice, 'pdf')}
              download
              variant="default"
            >
              {t('dashboard.exportPdf')}
            </Button>
            <Button
              component="a"
              href={reportsApi.dashboardExportUrl(choice, 'xlsx')}
              download
            >
              {t('dashboard.exportExcel')}
            </Button>
          </Group>
        ) : (
          <Group gap="xs">
            <Button variant="default" disabled>
              {t('dashboard.exportPdf')}
            </Button>
            <Button disabled>{t('dashboard.exportExcel')}</Button>
          </Group>
        )}
      </Group>

      <Stack gap="xs">
        <Chip.Group multiple={false} value={preset} onChange={pickPreset}>
          <Group gap="xs" role="radiogroup" aria-label={t('dashboard.periodLabel')}>
            {PRESETS.map((key) => (
              <Chip key={key} value={key} variant="outline">
                {t(`dashboard.period.${key}`)}
              </Chip>
            ))}
          </Group>
        </Chip.Group>
        {preset === 'custom' && (
          <Group align="flex-end" gap="sm">
            <DateField label={t('dashboard.from')} value={start} onChange={setStart} w={160} />
            <DateField
              label={t('dashboard.to')}
              value={end}
              onChange={setEnd}
              min={/^\d{4}-\d{2}-\d{2}$/.test(start) ? start : undefined}
              w={160}
            />
            <Button
              variant="light"
              disabled={!/^\d{4}-\d{2}-\d{2}$/.test(start) || !/^\d{4}-\d{2}-\d{2}$/.test(end)}
              onClick={() => setChoice({ period: 'custom', start, end })}
            >
              {t('dashboard.apply')}
            </Button>
            <Text fz="xs" c="dimmed">
              {t('dashboard.customHint', {
                today: fullDate(todayIso(), language),
              })}
            </Text>
          </Group>
        )}
        {data && (
          <Text fz="sm" c="dimmed">
            {t('dashboard.range', {
              start: fullDate(data.period.start, language),
              end: fullDate(data.period.end, language),
              pstart: fullDate(data.period.previous_start, language),
              pend: fullDate(data.period.previous_end, language),
            })}
            {data.generated_at &&
              ` · ${t('dashboard.generatedAt', {
                time: new Intl.DateTimeFormat(language, { timeStyle: 'short' }).format(
                  new Date(data.generated_at),
                ),
              })}`}
          </Text>
        )}
      </Stack>

      {error ? (
        <Alert color="red">
          {error instanceof ApiError ? error.message : t('errors.unexpected')}
        </Alert>
      ) : null}
      {loading && <Loader aria-label={t('dashboard.loading')} />}

      {data && s && (
        <>
          <SimpleGrid cols={{ base: 1, xs: 2, lg: 4 }}>
            <Stat label={t('dashboard.activeNow')} value={count(s.active_loans)}>
              {t('dashboard.pickupsInPeriod', {
                count: s.pickups,
                formatted: count(s.pickups),
              })}{' '}
              <Change value={s.pickups_change} />
            </Stat>
            <Stat label={t('dashboard.overdueNow')} value={count(s.overdue_loans)}>
              {s.active_loans > 0
                ? t('dashboard.overdueShare', {
                    percent: Math.round((s.overdue_loans / s.active_loans) * 100),
                  })
                : t('dashboard.noneActive')}
            </Stat>
            <Stat label={t('dashboard.fineRevenue')} value={money(s.fine_revenue)}>
              {t('dashboard.fineExtra', {
                outstanding: money(s.fines_outstanding),
                waived: money(s.fines_waived),
              })}{' '}
              <Change value={s.fine_revenue_change} />
            </Stat>
            <Stat label={t('dashboard.newMembers')} value={count(s.new_members)}>
              {t('dashboard.previousCount', {
                count: s.new_members_previous,
                formatted: count(s.new_members_previous),
              })}{' '}
              <Change value={s.new_members_change} />
            </Stat>
          </SimpleGrid>

          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <Card padding="lg">
              <Title order={3} size="h4">
                {t('dashboard.pickupsChart', { bucket: bucketName })}
              </Title>
              <Text fz="sm" c="dimmed" mb="sm">
                {t('dashboard.pickupsChartHint')}
              </Text>
              <LineChart
                h={220}
                data={pickupData}
                dataKey="label"
                curveType="linear"
                yAxisProps={{ allowDecimals: false }}
                withLegend
                withDots={pickupData.length <= 31}
                series={[
                  {
                    name: 'current',
                    label: t('dashboard.thisPeriod'),
                    color: 'var(--mantine-primary-color-filled)',
                  },
                  {
                    name: 'previous',
                    label: t('dashboard.previousPeriod'),
                    color: 'dark.3',
                    strokeDasharray: '5 4',
                  },
                ]}
              />
            </Card>
            <Card padding="lg">
              <Title order={3} size="h4">
                {t('dashboard.finesChart', { bucket: bucketName })}
              </Title>
              <Text fz="sm" c="dimmed" mb="sm">
                {t('dashboard.finesChartHint')}
              </Text>
              <BarChart
                h={220}
                data={fineData}
                dataKey="label"
                type="stacked"
                withLegend
                valueFormatter={money}
                yAxisProps={{ width: 90 }}
                series={[
                  {
                    name: 'counter',
                    label: t('dashboard.counter'),
                    color: 'var(--mantine-primary-color-filled)',
                  },
                  // Lilac differs in lightness from the primary in both light and dark mode.
                  {
                    name: 'online',
                    label: t('dashboard.online'),
                    color: 'lilac.3',
                  },
                ]}
              />
            </Card>
          </SimpleGrid>

          <SimpleGrid cols={{ base: 1, md: 2 }}>
            <Card padding="lg">
              <Group justify="space-between" wrap="wrap" gap="xs">
                <Title order={3} size="h4">
                  {t('dashboard.topTitle')}
                </Title>
                <SegmentedControl
                  size="xs"
                  value={topKind}
                  onChange={(v) => setTopKind(v as TopKind)}
                  data={(['all', 'books', 'magazines'] as const).map((k) => ({
                    value: k,
                    label: t(`dashboard.top.${k}`),
                  }))}
                />
              </Group>
              {data.top_items[topKind].length === 0 ? (
                <Text c="dimmed" mt="sm">
                  {t('dashboard.nothingInPeriod')}
                </Text>
              ) : (
                <Table mt="sm" verticalSpacing="xs">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>#</Table.Th>
                      <Table.Th>{t('dashboard.colTitle')}</Table.Th>
                      <Table.Th>{t('dashboard.colType')}</Table.Th>
                      <Table.Th ta="right">{t('dashboard.colPickups')}</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.top_items[topKind].map((item, i) => (
                      <Table.Tr key={`${item.kind}-${item.id}`}>
                        <Table.Td>{i + 1}</Table.Td>
                        <Table.Td>
                          {item.issue ? `${item.title} · ${item.issue}` : item.title}
                        </Table.Td>
                        <Table.Td>
                          {t(item.kind === 'book' ? 'dashboard.book' : 'dashboard.magazine')}
                        </Table.Td>
                        <Table.Td ta="right" fw={700}>
                          {item.loans}
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              )}
            </Card>
            <Card padding="lg">
              <Title order={3} size="h4">
                {t('dashboard.membersChart', { bucket: bucketName })}
              </Title>
              <Text fz="sm" c="dimmed" mb="sm">
                {t('dashboard.membersChartHint')}
              </Text>
              <BarChart
                h={200}
                data={memberData}
                yAxisProps={{ allowDecimals: false }}
                dataKey="label"
                type="stacked"
                withLegend
                series={[
                  {
                    name: 'adults',
                    label: t('dashboard.adults'),
                    color: 'var(--mantine-primary-color-filled)',
                  },
                  {
                    name: 'minors',
                    label: t('dashboard.minors'),
                    color: 'lilac.3',
                  },
                ]}
              />
            </Card>
          </SimpleGrid>
        </>
      )}

      {/* Not tied to the period, so shown even when the numbers fail to load. */}
      <Card padding="lg">
        <Group justify="space-between" wrap="wrap">
          <Title order={3} size="h4">
            {t('dashboard.overdueTitle')}
          </Title>
          <Anchor component={Link} to={'/staff/loans'} fw={700} fz="sm">
            {t('dashboard.seeLoans')}
          </Anchor>
        </Group>
        {overdueError ? (
          <Alert color="red" mt="sm">
            {overdueError instanceof ApiError ? overdueError.message : t('errors.unexpected')}
          </Alert>
        ) : overdue === null ? (
          <Loader size="sm" mt="sm" aria-label={t('dashboard.loadingOverdue')} />
        ) : overdue.length === 0 ? (
          <Text c="dimmed" mt="sm">
            {t('dashboard.noOverdue')}
          </Text>
        ) : (
          <Table.ScrollContainer minWidth={640}>
            <Table mt="sm" verticalSpacing="xs">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('dashboard.colMember')}</Table.Th>
                  <Table.Th>{t('dashboard.colCard')}</Table.Th>
                  <Table.Th>{t('dashboard.colItem')}</Table.Th>
                  <Table.Th>{t('dashboard.colDue')}</Table.Th>
                  <Table.Th>{t('dashboard.colLate')}</Table.Th>
                  <Table.Th ta="right">{t('dashboard.colFine')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {overdue.map((row) => (
                  <Table.Tr key={row.loan_id}>
                    <Table.Td>{row.member_name}</Table.Td>
                    <Table.Td>{row.card_number || '—'}</Table.Td>
                    <Table.Td>
                      {row.issue ? `${row.title} · ${row.issue}` : row.title}
                      <Text span c="dimmed" fz="xs">
                        {' '}
                        ·{' '}
                        {t('dashboard.registration', {
                          number: formatRegistration(row.registration_number),
                        })}
                      </Text>
                    </Table.Td>
                    <Table.Td>{fullDate(row.due_date, language)}</Table.Td>
                    <Table.Td>
                      <Badge color={row.days_late > 2 ? 'red' : 'yellow'} variant="light">
                        {t('dashboard.daysLate', { count: row.days_late })}
                      </Badge>
                    </Table.Td>
                    <Table.Td ta="right">{money(row.fine_so_far)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}
        {overduePages > 1 && (
          <Group justify="center" mt="sm">
            <Pagination value={overduePage} onChange={setOverduePage} total={overduePages} />
          </Group>
        )}
        <Text fz="xs" c="dimmed" mt="sm">
          {t('dashboard.privacyNote')}
        </Text>
      </Card>
    </Stack>
  )
}
