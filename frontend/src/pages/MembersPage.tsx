import {
  Badge,
  Card,
  Chip,
  Group,
  Loader,
  Modal,
  Pagination,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core'
import { useDebouncedValue, useMediaQuery } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { ApiError } from '../api/client'
import {
  loansApi,
  type MemberFilter,
  type MemberSort,
  type MemberSummary,
  type StaffLoan,
} from '../api/loans'
import { useAuth } from '../auth/useAuth'
import { SearchIcon } from '../components/icons'
import { LoanCheckModal, type Check } from '../components/LoanCheckModal'
import { MemberPanel } from '../components/MemberPanel'
import { useApiData } from '../hooks/useApiData'
import { formatCpf } from '../utils/br'
import { fullDate } from '../utils/dates'
import { brl } from '../utils/money'

const FILTERS: MemberFilter[] = ['all', 'active', 'late', 'fines', 'blocked', 'minor', 'inactive']
const PERIODS = ['3', '6', '12']
const PAGE_SIZE = 50
const COLUMNS: { key: MemberSort; label: string }[] = [
  { key: 'loans', label: 'members.loans' },
  { key: 'reservations', label: 'members.reservations' },
  { key: 'last_loan', label: 'members.lastLoan' },
  { key: 'joined', label: 'members.joined' },
]

/** Every member of the library, with what needs attention and all-time totals (staff). */
export function MembersPage() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const libraryId = Number(useParams().libraryId)
  const libraryName = user?.staff_roles.find((s) => s.library_id === libraryId)?.library_name
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const [filter, setFilter] = useState<MemberFilter>('all')
  const [period, setPeriod] = useState(3)
  const [search, setSearch] = useState('')
  const [q] = useDebouncedValue(search.trim(), 300)
  const [sort, setSort] = useState('name')
  const [page, setPage] = useState(1)
  const [openId, setOpenId] = useState<number | null>(null)

  const { data, reload } = useApiData(
    () => loansApi.libraryMembers(libraryId, { filter, q, period, sort, page }),
    JSON.stringify([libraryId, filter, q, period, sort, page]),
    { refreshOnFocus: true },
  )
  const counts = data?.counts
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  function sortBy(key: MemberSort) {
    // Numbers and dates start with the highest; a second click flips the order.
    setSort(sort === `-${key}` ? key : `-${key}`)
    setPage(1)
  }

  return (
    <Stack py="md">
      <div>
        <Title order={2}>{t('members.title')}</Title>
        <Text c="dimmed">
          {libraryName}
          {counts && ` · ${t('members.total', { count: counts.all })}`}
        </Text>
      </div>

      <Card>
        <Stack gap="sm">
          <Group align="flex-end" wrap="wrap">
            <TextInput
              style={{ flex: '1 1 280px' }}
              leftSection={<SearchIcon />}
              label={t('members.search')}
              placeholder={t('circulation.findMemberPlaceholder')}
              value={search}
              onChange={(e) => {
                setSearch(e.currentTarget.value)
                setPage(1)
              }}
            />
            <Select
              w={260}
              label={t('members.period')}
              data={PERIODS.map((p) => ({ value: p, label: t('members.months', { count: Number(p) }) }))}
              value={String(period)}
              allowDeselect={false}
              onChange={(value) => {
                if (value) setPeriod(Number(value))
                setPage(1)
              }}
            />
          </Group>
          <Chip.Group
            multiple={false}
            value={filter}
            onChange={(value) => {
              setFilter(value as MemberFilter)
              setPage(1)
            }}
          >
            <Group gap="xs" role="group" aria-label={t('members.filters')}>
              {FILTERS.map((f) => (
                <Chip key={f} value={f} radius="xl">
                  {t(`members.filter.${f}`)}
                  {counts && ` · ${counts[f]}`}
                </Chip>
              ))}
            </Group>
          </Chip.Group>
        </Stack>
      </Card>

      {data === null ? (
        <Loader />
      ) : data.results.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {t('members.empty')}
        </Text>
      ) : (
        <Card p={0}>
          <Table.ScrollContainer minWidth={900}>
            <Table verticalSpacing="sm" horizontalSpacing="md" highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>
                    <SortButton
                      label={t('members.member')}
                      state={sort === 'name' ? 'asc' : sort === '-name' ? 'desc' : null}
                      onClick={() => {
                        setSort(sort === 'name' ? '-name' : 'name')
                        setPage(1)
                      }}
                    />
                  </Table.Th>
                  <Table.Th>{t('members.status')}</Table.Th>
                  {COLUMNS.map((col) => (
                    <Table.Th key={col.key} ta="right">
                      <SortButton
                        label={t(col.label)}
                        state={sort === col.key ? 'asc' : sort === `-${col.key}` ? 'desc' : null}
                        onClick={() => sortBy(col.key)}
                      />
                    </Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.results.map((m) => (
                  <Table.Tr key={m.id}>
                    <Table.Td>
                      <UnstyledButton onClick={() => setOpenId(m.id)}>
                        <Text fw={700} size="sm">
                          {m.full_name}
                        </Text>
                        <Text size="xs" c="dimmed">
                          CPF {formatCpf(m.cpf)}
                        </Text>
                      </UnstyledButton>
                    </Table.Td>
                    <Table.Td>
                      <StatusBadges member={m} language={language} />
                    </Table.Td>
                    <Table.Td ta="right" fw={700}>
                      {m.loans_total}
                    </Table.Td>
                    <Table.Td ta="right" fw={700}>
                      {m.reservations_total}
                    </Table.Td>
                    <Table.Td ta="right">{m.last_loan ? fullDate(m.last_loan, language) : '—'}</Table.Td>
                    <Table.Td ta="right">{fullDate(m.joined_at, language)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}
      <Text size="sm" c="dimmed">
        {t('members.hint', { count: period })}
      </Text>

      {pages > 1 && (
        <Group justify="center">
          <Pagination total={pages} value={page} onChange={setPage} radius="xl" />
        </Group>
      )}

      {openId !== null && (
        <PanelModal
          libraryId={libraryId}
          memberId={openId}
          onClose={() => {
            setOpenId(null)
            reload()
          }}
        />
      )}
    </Stack>
  )
}

function SortButton({
  label,
  state,
  onClick,
}: {
  label: string
  state: 'asc' | 'desc' | null
  onClick: () => void
}) {
  return (
    <UnstyledButton
      onClick={onClick}
      fw={700}
      fz="sm"
      c={state ? undefined : 'dimmed'}
      aria-sort={state === 'asc' ? 'ascending' : state === 'desc' ? 'descending' : undefined}
    >
      {label} {state === 'asc' ? '↑' : state === 'desc' ? '↓' : ''}
    </UnstyledButton>
  )
}

function StatusBadges({ member, language }: { member: MemberSummary; language: string }) {
  const { t } = useTranslation()
  return (
    <Group gap={6}>
      {member.is_late && <Badge color="red">{t('members.tag.late')}</Badge>}
      {member.owed && (
        <Badge color="yellow" variant="light">
          {t('members.tag.owed', { amount: brl(member.owed, language) })}
        </Badge>
      )}
      {member.is_blocked && (
        <Badge color="red" variant="outline">
          {t('blocks.badge')}
        </Badge>
      )}
      {member.is_minor && <Badge color="lilac">{t('circulation.minor')}</Badge>}
      {!member.is_active && (
        <Badge color="gray" variant="outline">
          {t('members.tag.inactive')}
        </Badge>
      )}
    </Group>
  )
}

/** The Balcão panel in a pop-up, with its own pickup/return dialog. */
function PanelModal({
  libraryId,
  memberId,
  onClose,
}: {
  libraryId: number
  memberId: number
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [version, setVersion] = useState(0)
  const [check, setCheck] = useState<Check | null>(null)
  const phone = useMediaQuery('(max-width: 48em)')
  const { data: panel } = useApiData(
    () => loansApi.member(libraryId, memberId),
    `${libraryId}/${memberId}/${version}`,
  )
  const refresh = () => setVersion((v) => v + 1)

  async function cancel(loan: StaffLoan) {
    try {
      await loansApi.staffCancel(libraryId, loan.id)
      notifications.show({ color: 'green', message: t('circulation.cancelled') })
      refresh()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    }
  }

  return (
    <>
      <Modal
        opened={check === null}
        onClose={onClose}
        size="lg"
        title={t('members.panelTitle')}
        fullScreen={phone}
      >
        {panel === null ? (
          <Loader size="sm" />
        ) : (
          <MemberPanel
            libraryId={libraryId}
            panel={panel}
            rowProps={{
              onPickup: (loan) => setCheck({ loan, action: 'pickup' }),
              onReturn: (loan) => setCheck({ loan, action: 'return' }),
              onCancel: (loan) => void cancel(loan),
            }}
            onChange={refresh}
          />
        )}
      </Modal>
      {check && (
        <LoanCheckModal
          libraryId={libraryId}
          check={check}
          onClose={() => setCheck(null)}
          onDone={() => {
            setCheck(null)
            refresh()
          }}
        />
      )}
    </>
  )
}
