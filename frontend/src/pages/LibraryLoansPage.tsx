import {
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { formatRegistration } from '../api/catalog'
import { ApiError } from '../api/client'
import { loansApi, type LoanFilter, type StaffLoan } from '../api/loans'
import { reportsApi } from '../api/reports'
import { useAuth } from '../auth/useAuth'
import { DueCountdown } from '../components/DueCountdown'
import { SearchIcon } from '../components/icons'
import { LoanCheckModal, type Check } from '../components/LoanCheckModal'
import { useApiData } from '../hooks/useApiData'
import { formatCpf } from '../utils/br'
import { itemTitle } from '../utils/loans'
import { brl } from '../utils/money'

const FILTERS: LoanFilter[] = ['all', 'active', 'requested', 'soon', 'overdue']
const PAGE_SIZE = 50

/** Everything out of the library right now, most urgent first, with filters (staff). */
export function LibraryLoansPage() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const libraryId = Number(useParams().libraryId)
  const libraryName = user?.staff_roles.find((s) => s.library_id === libraryId)?.library_name
  const [status, setStatus] = useState<LoanFilter>('all')
  const [search, setSearch] = useState('')
  const [q] = useDebouncedValue(search.trim(), 300)
  const [page, setPage] = useState(1)
  const [check, setCheck] = useState<Check | null>(null)
  const language = i18n.resolvedLanguage ?? 'pt-BR'

  const { data, reload } = useApiData(
    () => loansApi.libraryLoans(libraryId, { status, q, page }),
    JSON.stringify([libraryId, status, q, page]),
    { refreshOnFocus: true },
  )

  async function cancel(loan: StaffLoan) {
    try {
      await loansApi.staffCancel(libraryId, loan.id)
      notifications.show({ color: 'green', message: t('circulation.cancelled') })
      reload()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    }
  }

  const counts = data?.counts
  const phone = useMediaQuery('(max-width: 48em)')

  function deadline(loan: StaffLoan) {
    if (loan.status === 'requested') return <DueCountdown date={loan.hold_until} kind="pickup" compact />
    if (!loan.due_date) return null
    return (
      <div>
        <DueCountdown date={loan.due_date} compact />
        {loan.accrued_fee && Number(loan.accrued_fee) > 0 && (
          <Text size="xs" c="red">
            {t('fines.accrued', { amount: brl(loan.accrued_fee, language) })}
          </Text>
        )}
      </div>
    )
  }

  function actions(loan: StaffLoan) {
    if (loan.status !== 'requested') {
      return (
        <Button size="xs" onClick={() => setCheck({ loan, action: 'return' })}>
          {t('circulation.registerReturn')}
        </Button>
      )
    }
    return (
      <>
        <Button size="xs" onClick={() => setCheck({ loan, action: 'pickup' })}>
          {t('circulation.confirmPickup')}
        </Button>
        <Button size="xs" variant="subtle" color="red" onClick={() => void cancel(loan)}>
          {t('circulation.cancelRequest')}
        </Button>
      </>
    )
  }
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack py="md">
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <div>
          <Title order={2}>{t('libraryLoans.title')}</Title>
          <Text c="dimmed">{libraryName}</Text>
        </div>
        {/* Exports follow the filter and search on screen. */}
        <Group gap="xs">
          <Button
            component="a"
            href={reportsApi.loansExportUrl(libraryId, { status, q }, 'csv')}
            download
            variant="default"
          >
            {t('libraryLoans.exportCsv')}
          </Button>
          <Button
            component="a"
            href={reportsApi.loansExportUrl(libraryId, { status, q }, 'pdf')}
            download
            variant="default"
          >
            {t('libraryLoans.exportPdf')}
          </Button>
        </Group>
      </Group>

      {counts && (
        <Group gap="xs">
          <Badge size="lg" variant="light" color="hub">
            {t('libraryLoans.summaryActive', { count: counts.active })}
          </Badge>
          <Badge size="lg" variant="light" color="red">
            {t('libraryLoans.summaryOverdue', { count: counts.overdue })}
          </Badge>
          <Badge size="lg" variant="light" color="lilac">
            {t('libraryLoans.summaryRequested', { count: counts.requested })}
          </Badge>
        </Group>
      )}

      <Card>
        <Stack gap="sm">
          <SegmentedControl
            fullWidth
            value={status}
            onChange={(value) => {
              setStatus(value as LoanFilter)
              setPage(1)
            }}
            data={FILTERS.map((f) => ({
              value: f,
              label: counts ? `${t(`libraryLoans.filter.${f}`)} (${counts[f]})` : t(`libraryLoans.filter.${f}`),
            }))}
            aria-label={t('libraryLoans.filterLabel')}
          />
          <TextInput
            leftSection={<SearchIcon />}
            placeholder={t('libraryLoans.searchPlaceholder')}
            aria-label={t('libraryLoans.searchPlaceholder')}
            value={search}
            onChange={(e) => {
              setSearch(e.currentTarget.value)
              setPage(1)
            }}
          />
        </Stack>
      </Card>

      {data === null ? (
        <Loader />
      ) : data.results.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {q ? t('libraryLoans.noResults') : t(`libraryLoans.empty.${status}`)}
        </Text>
      ) : phone ? (
        // Phones: one card per loan, so nothing sits off screen.
        <Stack gap="sm">
          {data.results.map((loan) => (
            <Card key={loan.id} padding="md">
              <Stack gap={8}>
                <Group justify="space-between" align="flex-start" wrap="nowrap">
                  <div style={{ minWidth: 0 }}>
                    <Text fw={700} size="sm">
                      {itemTitle(loan, t)}
                    </Text>
                    <Text size="xs" c="dimmed" ff="monospace">
                      {formatRegistration(loan.registration_number)}
                    </Text>
                  </div>
                  {loan.status === 'requested' && (
                    <Badge color="lilac" variant="light" style={{ flexShrink: 0 }}>
                      {t('loanStatus.requested')}
                    </Badge>
                  )}
                </Group>
                <Text size="sm">
                  {loan.member.full_name}{' '}
                  <Text span size="xs" c="dimmed">
                    · CPF {formatCpf(loan.member.cpf)}
                  </Text>
                </Text>
                {deadline(loan)}
                <Group gap={6}>
                  {actions(loan)}
                </Group>
              </Stack>
            </Card>
          ))}
        </Stack>
      ) : (
        <Card p={0}>
          <Table.ScrollContainer minWidth={860}>
            <Table verticalSpacing="sm" horizontalSpacing="md" highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('libraryLoans.member')}</Table.Th>
                  <Table.Th>{t('libraryLoans.item')}</Table.Th>
                  <Table.Th>{t('libraryLoans.since')}</Table.Th>
                  <Table.Th w={220}>{t('libraryLoans.deadline')}</Table.Th>
                  <Table.Th>{t('libraryLoans.renewals')}</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((loan) => (
                  <Table.Tr key={loan.id}>
                    <Table.Td>
                      <Text fw={700} size="sm">
                        {loan.member.full_name}
                      </Text>
                      <Text size="xs" c="dimmed">
                        CPF {formatCpf(loan.member.cpf)}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <Text size="sm" lineClamp={2}>
                        {itemTitle(loan, t)}
                      </Text>
                      <Text size="xs" c="dimmed" ff="monospace">
                        {formatRegistration(loan.registration_number)}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      {loan.status === 'requested' ? (
                        <Badge color="lilac" variant="light">
                          {t('loanStatus.requested')}
                        </Badge>
                      ) : (
                        <Text size="sm">
                          {loan.picked_up_at
                            ? new Date(loan.picked_up_at).toLocaleDateString(language)
                            : '—'}
                        </Text>
                      )}
                    </Table.Td>
                    <Table.Td>
                      {deadline(loan)}
                    </Table.Td>
                    <Table.Td>
                      <Text size="sm">
                        {loan.status === 'active'
                          ? `${loan.renewals}/${loan.renewals + loan.renewals_left}`
                          : '—'}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <Group gap={6} justify="flex-end" wrap="nowrap">
                        {actions(loan)}
                      </Group>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}

      {pages > 1 && (
        <Group justify="center">
          <Pagination total={pages} value={page} onChange={setPage} radius="xl" />
        </Group>
      )}

      {check && (
        <LoanCheckModal
          libraryId={libraryId}
          check={check}
          onClose={() => setCheck(null)}
          onDone={() => {
            setCheck(null)
            reload()
          }}
        />
      )}
    </Stack>
  )
}
