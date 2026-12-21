import {
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Card,
  Group,
  Loader,
  Modal,
  SegmentedControl,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router'

import { formatRegistration } from '../api/catalog'
import { ApiError } from '../api/client'
import type { Fine } from '../api/fines'
import { useAuth } from '../auth/useAuth'
import { finesApi } from '../api/fines'
import { loansApi, type Loan, type Reservation } from '../api/loans'
import { BookCover } from '../components/BookCover'
import { DueCountdown } from '../components/DueCountdown'
import { ClockIcon } from '../components/icons'
import { MyBlocks } from '../components/MyBlocks'
import { MyFines } from '../components/MyFines'
import { useApiData } from '../hooks/useApiData'
import { daysUntil, shortDate } from '../utils/dates'
import { itemLink, itemTitle } from '../utils/loans'
import { FINE_COLORS, isUnsettled } from '../utils/fines'
import { brl } from '../utils/money'

type Scope = 'current' | 'line' | 'fines' | 'history'

type Item = Loan | Reservation | Fine

interface LibraryRef {
  id: number
  name: string
}

/** The person's libraries and any other library in the items (e.g. one they left), by name. */
function librariesOf(
  memberships: { library_id: number; library_name: string }[],
  items: Item[],
): LibraryRef[] {
  const byId = new Map<number, string>()
  for (const m of memberships) byId.set(m.library_id, m.library_name)
  for (const item of items) byId.set(item.library.id, item.library.name)
  return [...byId].map(([id, name]) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name))
}

/** The member's requests and loans in every library, places in line, fines and history. */
export function MyLoansPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [params] = useSearchParams()
  const [scope, setScope] = useState<Scope>(
    (['current', 'line', 'fines', 'history'] as const).find((s) => s === params.get('tab')) ??
      'current',
  )
  const { data: loans, reload } = useApiData(
    () =>
      scope === 'line' || scope === 'fines' ? Promise.resolve([]) : loansApi.mine(scope),
    scope,
  )
  const { data: lines, reload: reloadLines } = useApiData(() => loansApi.myReservations(), 'lines')
  const { data: fines, reload: reloadFines } = useApiData(() => finesApi.mine(), 'fines')
  const refresh = () => {
    reload()
    reloadLines()
    reloadFines()
  }
  const lineCount = lines?.length ?? 0
  const fineCount = fines?.filter(isUnsettled).length ?? 0
  // Which library to show; kept when switching tabs.
  const [libraryId, setLibraryId] = useState<number | 'all'>('all')

  // The current tab's items, all with their library.
  const items: Item[] | null =
    scope === 'fines' ? fines : scope === 'line' ? lines : loans
  const libraries = librariesOf(user?.memberships ?? [], items ?? [])
  // With items in 2+ libraries: a filter, and one block per library.
  const split = libraries.length >= 2
  // A library no longer in the list (e.g. after leaving it) falls back to all.
  const selected = libraries.some((l) => l.id === libraryId) ? libraryId : 'all'

  function list(subset: Item[]): ReactNode {
    if (scope === 'fines') return <MyFines fines={subset as Fine[]} onChange={refresh} />
    if (scope === 'line') {
      return (
        <Stack>
          {(subset as Reservation[]).map((reservation) => (
            <ReservationCard key={reservation.id} reservation={reservation} onChange={refresh} />
          ))}
        </Stack>
      )
    }
    if (scope === 'current') {
      return (
        <Stack>
          {(subset as Loan[]).map((loan) => (
            <LoanCard key={loan.id} loan={loan} onChange={refresh} />
          ))}
        </Stack>
      )
    }
    return <HistoryTable loans={subset as Loan[]} withLibrary={!split} />
  }

  function summary(subset: Item[]): string {
    if (scope === 'current') {
      const loansOut = (subset as Loan[]).filter((loan) => loan.status === 'active').length
      const requested = subset.length - loansOut
      return [
        loansOut > 0 ? t('home.loansActive', { count: loansOut }) : '',
        requested > 0 ? t('home.loansRequested', { count: requested }) : '',
      ]
        .filter(Boolean)
        .join(' · ')
    }
    if (scope === 'line') return t('home.loansInLine', { count: subset.length })
    if (scope === 'fines') {
      const open = (subset as Fine[]).filter(isUnsettled).length
      return open > 0 ? t('myLoans.summaryFines', { count: open }) : t('myLoans.summaryNoFines')
    }
    return t('myLoans.summaryHistory', { count: subset.length })
  }

  const emptyText =
    scope === 'fines'
      ? t('fines.myEmpty')
      : scope === 'line'
        ? t('line.myEmpty')
        : t(scope === 'current' ? 'myLoans.empty' : 'myLoans.emptyHistory')

  let content
  if (items === null) {
    content = <Loader />
  } else if (items.length === 0) {
    content = (
      <Text c="dimmed" py="lg">
        {emptyText}
      </Text>
    )
  } else if (!split) {
    content = list(items)
  } else {
    const shown = selected === 'all' ? libraries : libraries.filter((l) => l.id === selected)
    const memberOf = new Set((user?.memberships ?? []).map((m) => m.library_id))
    content = (
      <Stack gap="xl">
        {shown.map((library) => {
          const subset = items.filter((item) => item.library.id === library.id)
          return (
            <Stack key={library.id} gap="sm" component="section" aria-label={library.name}>
              <Group justify="space-between" align="baseline" gap="xs">
                <Group align="baseline" gap="sm">
                  <Title order={3} size="h4">
                    {library.name}
                  </Title>
                  <Text size="sm" c="dimmed">
                    {subset.length > 0 ? summary(subset) : ''}
                  </Text>
                </Group>
                {memberOf.has(library.id) && (
                  <Anchor component={Link} to={`/libraries/${library.id}/catalog`} size="sm" fw={700}>
                    {t('myLoans.seeCatalog')}
                  </Anchor>
                )}
              </Group>
              {subset.length > 0 ? (
                list(subset)
              ) : (
                <Text c="dimmed" size="sm">
                  {t('myLoans.nothingHere')}
                </Text>
              )}
            </Stack>
          )
        })}
      </Stack>
    )
  }

  return (
    <Stack py="md">
      <Title order={2}>{t('myLoans.title')}</Title>
      <MyBlocks />
      <SegmentedControl
        value={scope}
        onChange={(value) => setScope(value as Scope)}
        data={[
          { value: 'current', label: t('myLoans.current') },
          {
            value: 'line',
            label: lineCount > 0 ? `${t('line.myTitle')} (${lineCount})` : t('line.myTitle'),
          },
          {
            value: 'fines',
            label: fineCount > 0 ? `${t('fines.myTitle')} (${fineCount})` : t('fines.myTitle'),
          },
          { value: 'history', label: t('myLoans.history') },
        ]}
        aria-label={t('myLoans.title')}
        style={{ alignSelf: 'flex-start' }}
      />
      {split && items !== null && items.length > 0 && (
        <Group gap="xs" role="group" aria-label={t('myLoans.libraryFilter')}>
          {[{ id: 'all' as const, name: t('myLoans.allLibraries') }, ...libraries].map(
            (library) => {
              const count =
                library.id === 'all'
                  ? items.length
                  : items.filter((item) => item.library.id === library.id).length
              const active = selected === library.id
              return (
                  <Button
                    key={library.id}
                    radius="xl"
                    size="sm"
                    variant={active ? 'filled' : 'default'}
                    aria-pressed={active}
                    onClick={() => setLibraryId(library.id)}
                    rightSection={
                      <Badge size="sm" variant={active ? 'white' : 'light'} circle>
                        {count}
                      </Badge>
                    }
                  >
                    {library.name}
                  </Button>
              )
            },
          )}
        </Group>
      )}
      {content}
    </Stack>
  )
}

function LoanCard({ loan, onChange }: { loan: Loan; onChange: () => void }) {
  const { t, i18n } = useTranslation()
  const [confirm, setConfirm] = useState<'renew' | 'cancel' | null>(null)
  const [busy, setBusy] = useState(false)
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const late = loan.status === 'active' && loan.due_date !== null && daysUntil(loan.due_date) < 0

  async function run() {
    setBusy(true)
    try {
      if (confirm === 'renew') {
        const renewed = await loansApi.renew(loan.id)
        notifications.show({
          color: 'green',
          message: t('myLoans.renewed', {
            date: shortDate(renewed.due_date ?? '', language),
          }),
        })
      } else {
        await loansApi.cancel(loan.id)
        notifications.show({ color: 'green', message: t('myLoans.cancelled') })
      }
      onChange()
    } catch (err) {
      notifications.show({
        color: 'red',
        autoClose: 8000,
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
      setConfirm(null)
    }
  }

  return (
    <Card>
      <Group align="flex-start" wrap="nowrap" gap="md">
        <Box w={64} style={{ flexShrink: 0 }}>
          <BookCover src={loan.item.cover_url} title={loan.item.title} />
        </Box>
        <Stack gap={6} style={{ flex: 1, minWidth: 0 }}>
          <div>
            <Anchor component={Link} to={itemLink(loan)} fw={700} c="inherit">
              {itemTitle(loan, t)}
            </Anchor>
            <Text size="sm" c="dimmed">
              {loan.library.name} ·{' '}
              {t('myLoans.copy', {
                number: formatRegistration(loan.registration_number),
              })}
            </Text>
          </div>
          {loan.status === 'requested' ? (
            <>
              {loan.from_reservation ? (
                <Badge color="green" variant="light" style={{ alignSelf: 'flex-start' }}>
                  {t('line.arrived')}
                </Badge>
              ) : (
                <Badge color="lilac" variant="light" style={{ alignSelf: 'flex-start' }}>
                  {t('myLoans.waitingPickup')}
                </Badge>
              )}
              <DueCountdown date={loan.hold_until} kind="pickup" />
              <Text size="xs" c="dimmed">
                {t('myLoans.pickupHint')}
              </Text>
            </>
          ) : (
            loan.due_date && (
              <>
                <DueCountdown date={loan.due_date} />
                {late ? (
                  <Alert color="red" p="xs">
                    {t('myLoans.lateHint')}
                    {loan.accrued_fee && Number(loan.accrued_fee) > 0 && (
                      <Text size="sm" fw={700} mt={4}>
                        {t('fines.accrued', { amount: brl(loan.accrued_fee, language) })}
                      </Text>
                    )}
                  </Alert>
                ) : (
                  <Text size="xs" c="dimmed">
                    {loan.someone_waiting
                      ? t('line.noRenewWaiting')
                      : loan.renewals_left > 0
                        ? t('myLoans.renewalsLeft', {
                            count: loan.renewals_left,
                          })
                        : t('myLoans.noRenewals')}
                  </Text>
                )}
              </>
            )
          )}
          <Group gap="xs">
            {loan.can_renew && (
              <Button size="xs" onClick={() => setConfirm('renew')}>
                {t('myLoans.renew')}
              </Button>
            )}
            {loan.status === 'requested' && (
              <Button size="xs" variant="light" color="red" onClick={() => setConfirm('cancel')}>
                {t('myLoans.cancel')}
              </Button>
            )}
          </Group>
        </Stack>
      </Group>
      <Modal
        opened={confirm !== null}
        onClose={() => setConfirm(null)}
        title={t(confirm === 'renew' ? 'myLoans.renew' : 'myLoans.cancel')}
      >
        <Stack>
          <Text>
            {confirm === 'renew'
              ? t('myLoans.renewConfirm', { title: itemTitle(loan, t) })
              : t('myLoans.cancelConfirm', { title: itemTitle(loan, t) })}
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirm(null)}>
              {t('common.back')}
            </Button>
            <Button
              color={confirm === 'cancel' ? 'red' : undefined}
              loading={busy}
              onClick={() => void run()}
            >
              {t(confirm === 'renew' ? 'myLoans.renew' : 'myLoans.cancel')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Card>
  )
}

const STATUS_COLORS: Record<string, string> = {
  returned: 'green',
  cancelled: 'gray',
  expired: 'yellow',
  lost: 'red',
}

function HistoryTable({ loans, withLibrary }: { loans: Loan[]; withLibrary: boolean }) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const when = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(language) : '—')
  return (
    <Card p={0}>
      <Table.ScrollContainer minWidth={560}>
        <Table verticalSpacing="sm" horizontalSpacing="md">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('myLoans.item')}</Table.Th>
              {withLibrary && <Table.Th>{t('myLoans.library')}</Table.Th>}
              <Table.Th>{t('myLoans.pickedUp')}</Table.Th>
              <Table.Th>{t('myLoans.returned')}</Table.Th>
              <Table.Th>{t('myLoans.status')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {loans.map((loan) => (
              <Table.Tr key={loan.id}>
                <Table.Td>
                  <Anchor component={Link} to={itemLink(loan)} size="sm">
                    {itemTitle(loan, t)}
                  </Anchor>
                </Table.Td>
                {withLibrary && <Table.Td>{loan.library.name}</Table.Td>}
                <Table.Td>{when(loan.picked_up_at)}</Table.Td>
                <Table.Td>{when(loan.returned_at)}</Table.Td>
                <Table.Td>
                  <Group gap={6}>
                    <Badge color={STATUS_COLORS[loan.status] ?? 'gray'} variant="light">
                      {t(`loanStatus.${loan.status}`)}
                    </Badge>
                    {loan.fine && (
                      <Badge color={FINE_COLORS[loan.fine.status]} variant="outline">
                        {t('fines.badge', { amount: brl(loan.fine.amount, language) })}
                      </Badge>
                    )}
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Card>
  )
}

function ReservationCard({
  reservation,
  onChange,
}: {
  reservation: Reservation
  onChange: () => void
}) {
  const { t } = useTranslation()
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)

  async function leave() {
    setBusy(true)
    try {
      await loansApi.leaveLine(reservation.id)
      notifications.show({ color: 'green', message: t('line.left') })
      onChange()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
      setConfirm(false)
    }
  }

  return (
    <Card>
      <Group align="flex-start" wrap="nowrap" gap="md">
        <Box w={64} style={{ flexShrink: 0 }}>
          <BookCover src={reservation.item.cover_url} title={reservation.item.title} />
        </Box>
        <Stack gap={6} style={{ flex: 1, minWidth: 0 }}>
          <div>
            <Anchor component={Link} to={itemLink(reservation)} fw={700} c="inherit">
              {itemTitle(reservation, t)}
            </Anchor>
            <Text size="sm" c="dimmed">
              {reservation.library.name}
            </Text>
          </div>
          <Group gap={6} wrap="nowrap">
            <ClockIcon size={16} />
            <Text size="sm" fw={700}>
              {t('line.position', {
                count: reservation.position,
                ordinal: true,
              })}
            </Text>
          </Group>
          {reservation.blocked ? (
            <Alert color="yellow" p="xs">
              <Text size="sm">{t('line.blocked', { reason: reservation.blocked.message })}</Text>
            </Alert>
          ) : (
            <Text size="xs" c="dimmed">
              {t('line.howItWorks')}
            </Text>
          )}
        </Stack>
        <Button size="xs" variant="subtle" color="red" onClick={() => setConfirm(true)}>
          {t('line.leave')}
        </Button>
      </Group>
      <Modal opened={confirm} onClose={() => setConfirm(false)} title={t('line.leave')}>
        <Stack>
          <Text>{t('line.leaveConfirm')}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirm(false)}>
              {t('common.cancel')}
            </Button>
            <Button color="red" loading={busy} onClick={() => void leave()}>
              {t('line.leave')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Card>
  )
}
