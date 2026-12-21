import {
  Alert,
  Badge,
  Card,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { finesApi, type FineFilter } from '../api/fines'
import { useAuth } from '../auth/useAuth'
import { SearchIcon } from '../components/icons'
import { StaffFineRow } from '../components/StaffFineRow'
import { useApiData } from '../hooks/useApiData'
import { brl } from '../utils/money'

const FILTERS: FineFilter[] = ['pending', 'open', 'weeks4', 'weeks8', 'closed']
const PAGE_SIZE = 50

/** The library's fines by situation (staff). The +4 / +8 weeks lists show who to contact. */
export function LibraryFinesPage() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const libraryId = Number(useParams().libraryId)
  const libraryName = user?.staff_roles.find((s) => s.library_id === libraryId)?.library_name
  const [status, setStatus] = useState<FineFilter>('open')
  const [search, setSearch] = useState('')
  const [q] = useDebouncedValue(search.trim(), 300)
  const [page, setPage] = useState(1)
  const language = i18n.resolvedLanguage ?? 'pt-BR'

  const { data, reload } = useApiData(
    () => finesApi.library(libraryId, { status, q, page }),
    JSON.stringify([libraryId, status, q, page]),
  )
  const counts = data?.counts
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack py="md">
      <div>
        <Title order={2}>{t('fines.pageTitle')}</Title>
        <Text c="dimmed">{libraryName}</Text>
      </div>

      {data && (
        <Group gap="xs">
          <Badge size="lg" variant="light" color="red">
            {t('fines.summaryOwed', { amount: brl(data.owed, language) })}
          </Badge>
          {counts && counts.pending > 0 && (
            <Badge size="lg" variant="light" color="yellow">
              {t('fines.summaryPending', { count: counts.pending })}
            </Badge>
          )}
        </Group>
      )}

      <Card>
        <Stack gap="sm">
          <SegmentedControl
            fullWidth
            value={status}
            onChange={(value) => {
              setStatus(value as FineFilter)
              setPage(1)
            }}
            data={FILTERS.map((f) => ({
              value: f,
              label: counts ? `${t(`fines.filter.${f}`)} (${counts[f]})` : t(`fines.filter.${f}`),
            }))}
            aria-label={t('fines.filterLabel')}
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

      {(status === 'weeks4' || status === 'weeks8') && (
        <Alert color={status === 'weeks8' ? 'red' : 'yellow'}>
          {t(`fines.agingHint.${status}`)}
        </Alert>
      )}

      {data === null ? (
        <Loader />
      ) : data.results.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {q ? t('libraryLoans.noResults') : t(`fines.empty.${status}`)}
        </Text>
      ) : (
        <Stack gap="sm">
          {data.results.map((fine) => (
            <StaffFineRow
              key={fine.id}
              libraryId={libraryId}
              fine={fine}
              showMember
              onDone={reload}
            />
          ))}
        </Stack>
      )}

      {pages > 1 && (
        <Pagination value={page} onChange={setPage} total={pages} style={{ alignSelf: 'center' }} />
      )}
    </Stack>
  )
}
