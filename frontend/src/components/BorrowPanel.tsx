import { Alert, Anchor, Button, Group, Modal, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ApiError } from '../api/client'
import {
  loansApi,
  type Loan,
  type LoanRule,
  type MyLoan,
  type MyReservation,
  type Reservation,
} from '../api/loans'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { shortDate } from '../utils/dates'
import { DueCountdown } from './DueCountdown'
import { ClockIcon } from './icons'
import { JoinLibrary } from './JoinLibrary'

interface Props {
  libraryId: number
  /** What a request asks for: the book or the magazine issue. */
  request: () => Promise<Loan>
  myLoan: MyLoan | null | undefined
  /** Join the waiting line for this book or issue. */
  reserve: () => Promise<Reservation>
  myReservation: MyReservation | null | undefined
  available: number
  restricted: boolean
  active: boolean
  /** What differs from the general rule; reading-only items are not lent. */
  rule?: LoanRule
  onChange: () => void
  compact?: boolean
}

/**
 * The member's way to borrow: "Pedir empréstimo" holds a copy until the end of the
 * pickup window; staff hand it over at the counter. Shows the open request or loan
 * instead when there is one, and why borrowing is not possible otherwise. With no copy
 * free, the member joins the waiting line instead and sees their place in it.
 */
export function BorrowPanel({
  libraryId,
  request,
  myLoan,
  reserve,
  myReservation,
  available,
  restricted,
  active,
  rule,
  onChange,
  compact = false,
}: Props) {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const [confirming, setConfirming] = useState(false)
  const [leaving, setLeaving] = useState(false)
  const [busy, setBusy] = useState(false)
  const isMember = user?.memberships.some((m) => m.library_id === libraryId) ?? false
  const { data: general } = useApiData(
    () => (confirming ? loansApi.settings(libraryId) : Promise.resolve(null)),
    `${libraryId}/${confirming}`,
  )
  // The general rule with this item's differences (e.g. a 3-day loan).
  const rules = general && {
    ...general,
    loan_days: rule?.loan_days ?? general.loan_days,
    renewals_allowed: rule?.renewals_allowed ?? general.renewals_allowed,
  }
  const language = i18n.resolvedLanguage ?? 'pt-BR'

  if (myLoan) {
    return (
      <Stack gap={6}>
        {myLoan.status === 'requested' ? (
          <>
            <Text size="sm" fw={700}>
              {t('borrow.requested')}
            </Text>
            <DueCountdown date={myLoan.hold_until} kind="pickup" compact={compact} />
          </>
        ) : (
          <>
            <Text size="sm" fw={700}>
              {t('borrow.onLoan')}
            </Text>
            {myLoan.due_date && <DueCountdown date={myLoan.due_date} compact={compact} />}
          </>
        )}
        <Anchor component={Link} to="/loans" size="sm">
          {t('borrow.seeMyLoans')}
        </Anchor>
      </Stack>
    )
  }

  if (restricted || !active) return null

  if (rule?.local_only) {
    return (
      <Alert color="yellow" p="xs" title={t('rules.readHere')}>
        <Text size="sm">{t('rules.readHereHint')}</Text>
      </Alert>
    )
  }

  function failed(err: unknown) {
    notifications.show({
      color: 'red',
      autoClose: 8000,
      message: err instanceof ApiError ? err.message : t('errors.unexpected'),
    })
  }

  if (myReservation) {
    async function leaveLine() {
      setBusy(true)
      try {
        await loansApi.leaveLine(myReservation!.id)
        notifications.show({ color: 'green', message: t('line.left') })
        onChange()
      } catch (err) {
        failed(err)
      } finally {
        setBusy(false)
        setLeaving(false)
      }
    }
    return (
      <Stack gap={6}>
        <Group gap={6} wrap="nowrap">
          <ClockIcon size={compact ? 14 : 16} />
          <Text size="sm" fw={700}>
            {t('line.position', { count: myReservation.position, ordinal: true })}
          </Text>
        </Group>
        <Text size="xs" c="dimmed">
          {t('line.howItWorks')}
        </Text>
        {myReservation.blocked && (
          <Alert color="yellow" p="xs">
            <Text size="sm">{t('line.blocked', { reason: myReservation.blocked.message })}</Text>
          </Alert>
        )}
        <Group gap="xs">
          <Button size="xs" variant="subtle" color="red" onClick={() => setLeaving(true)}>
            {t('line.leave')}
          </Button>
          <Anchor component={Link} to="/loans" size="sm">
            {t('borrow.seeMyLoans')}
          </Anchor>
        </Group>
        <Modal opened={leaving} onClose={() => setLeaving(false)} title={t('line.leave')}>
          <Stack>
            <Text>{t('line.leaveConfirm')}</Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setLeaving(false)}>
                {t('common.cancel')}
              </Button>
              <Button color="red" loading={busy} onClick={() => void leaveLine()}>
                {t('line.leave')}
              </Button>
            </Group>
          </Stack>
        </Modal>
      </Stack>
    )
  }

  if (!isMember) {
    return <JoinLibrary libraryId={libraryId} variant={compact ? 'card' : 'page'} />
  }

  const joining = available === 0

  async function confirm() {
    setBusy(true)
    try {
      if (joining) {
        const reservation = await reserve()
        notifications.show({
          color: 'green',
          autoClose: 8000,
          message: t('line.joined', { count: reservation.position, ordinal: true }),
        })
      } else {
        const loan = await request()
        notifications.show({
          color: 'green',
          autoClose: 8000,
          message: t('borrow.done', { date: shortDate(loan.hold_until, language) }),
        })
      }
      onChange()
    } catch (err) {
      failed(err)
    } finally {
      setBusy(false)
      setConfirming(false)
    }
  }

  return (
    <>
      <Button
        size={compact ? 'xs' : 'md'}
        variant={joining ? 'light' : 'filled'}
        onClick={() => setConfirming(true)}
        style={{ alignSelf: 'flex-start' }}
      >
        {joining ? t('line.join') : t('borrow.request')}
      </Button>
      <Modal
        opened={confirming}
        onClose={() => setConfirming(false)}
        title={joining ? t('line.join') : t('borrow.request')}
      >
        <Stack>
          {!rules ? (
            <Text c="dimmed">…</Text>
          ) : joining ? (
            <Text>
              {t('line.explain', { count: rules.pickup_days, days: rules.loan_days })}
            </Text>
          ) : (
            <Text>
              {t('borrow.explain', {
                count: rules.pickup_days,
                days: rules.loan_days,
                renewals: rules.renewals_allowed,
              })}
            </Text>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </Button>
            <Button loading={busy} onClick={() => void confirm()}>
              {joining ? t('line.confirmJoin') : t('borrow.confirm')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  )
}
