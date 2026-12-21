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

/** The member's requests and loans, places in line, fines and history. */
export function MyLoansPage() {
  const { t } = useTranslation()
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
  const items: Item[] | null = scope === 'fines' ? fines : scope === 'line' ? lines : loans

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
    return <HistoryTable loans={subset as Loan[]} />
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
  } else {
    content = list(items)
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
              {t('myLoans.copy', { number: formatRegistration(loan.registration_number) })}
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

function HistoryTable({ loans }: { loans: Loan[] }) {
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
