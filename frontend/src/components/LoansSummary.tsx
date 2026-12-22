import { Alert, Anchor, Box, Card, Group, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { finesApi } from '../api/fines'
import { loansApi, type Loan } from '../api/loans'
import { useApiData } from '../hooks/useApiData'
import { daysUntil, shortDate } from '../utils/dates'
import { itemTitle } from '../utils/loans'
import { owedTotal } from '../utils/fines'
import { brl } from '../utils/money'
import { BookCover } from './BookCover'
import { DueCountdown } from './DueCountdown'

/** The date that matters for a loan: pick up by (requests) or return by (loans). */
function keyDate(loan: Loan): string {
  return loan.status === 'requested' ? loan.hold_until : (loan.due_date ?? loan.hold_until)
}

/** Home page card: how many loans and requests, and the most urgent one. */
export function LoansSummary() {
  const { t, i18n } = useTranslation()
  const { data: loans } = useApiData(() => loansApi.mine(), 'home')
  const { data: lines } = useApiData(() => loansApi.myReservations(), 'home-lines')
  const { data: fines } = useApiData(() => finesApi.mine(), 'home-fines')
  if (!loans || !lines || !fines) return null
  const owed = owedTotal(fines)
  if (loans.length === 0 && lines.length === 0 && owed === 0) return null

  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const active = loans.filter((l) => l.status === 'active').length
  const requested = loans.length - active
  const urgent = [...loans].sort((a, b) => daysUntil(keyDate(a)) - daysUntil(keyDate(b)))[0]
  // Late (past the due date) and due soon (today to 2 days) are told apart.
  const late = loans.filter((l) => l.status === 'active' && daysUntil(keyDate(l)) < 0).length
  // Loans on hand only: a pickup deadline is shown as "aguardando retirada", not as due.
  const dueSoon = loans.filter((l) => {
    const days = daysUntil(keyDate(l))
    return l.status === 'active' && days >= 0 && days <= 2
  }).length
  // In-app notice until email arrives: a copy came back for someone in line.
  const arrived = loans.filter((l) => l.status === 'requested' && l.from_reservation)

  return (
    <Card padding="lg">
      <Stack gap="sm">
        <Group justify="space-between" align="flex-start">
          <div>
            <Title order={2} size="h3">
              {t('home.loansTitle')}
            </Title>
            <Text c="dimmed" size="sm">
              {[
                active > 0 && t('home.loansActive', { count: active }),
                requested > 0 && t('home.loansRequested', { count: requested }),
                late > 0 && t('home.loansLate', { count: late }),
                dueSoon > 0 && t('home.loansSoon', { count: dueSoon }),
                lines.length > 0 && t('home.loansInLine', { count: lines.length }),
              ]
                .filter(Boolean)
                .join(' · ')}
            </Text>
          </div>
          <Anchor component={Link} to="/loans" size="sm" fw={700}>
            {t('home.loansSeeAll')}
          </Anchor>
        </Group>
        {owed > 0 && (
          <Alert color="red" title={t('fines.owedTitle', { amount: brl(owed, language) })}>
            {t('fines.homeHint')}{' '}
            <Anchor component={Link} to="/loans?tab=fines" size="sm" fw={700}>
              {t('fines.seeFines')}
            </Anchor>
          </Alert>
        )}
        {arrived.map((loan) => (
          <Alert key={loan.id} color="green" title={t('line.arrivedTitle')}>
            {t('line.arrivedText', {
              title: itemTitle(loan, t),
              date: shortDate(loan.hold_until, language),
            })}
          </Alert>
        ))}
        {urgent && (
          <Group wrap="nowrap" align="center">
            <Box w={44} style={{ flexShrink: 0 }}>
              <BookCover src={urgent.item.cover_url} title={urgent.item.title} />
            </Box>
            <Stack gap={4} style={{ flex: 1, minWidth: 0 }}>
              <Text fw={700} size="sm" lineClamp={1}>
                {itemTitle(urgent, t)}
              </Text>
              <DueCountdown
                date={keyDate(urgent)}
                kind={urgent.status === 'requested' ? 'pickup' : 'due'}
                compact
              />
            </Stack>
          </Group>
        )}
      </Stack>
    </Card>
  )
}
