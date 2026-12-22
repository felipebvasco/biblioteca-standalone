import {
  Alert,
  Badge,
  Card,
  Group,
  Loader,
  Pagination,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { loansApi, type QueueSummary } from '../api/loans'
import { useLibrary } from '../auth/useLibrary'
import { BookCover } from '../components/BookCover'
import { ClockIcon, SearchIcon } from '../components/icons'
import { QueueModal } from '../components/QueueButton'
import { useApiData } from '../hooks/useApiData'
import { shortDate } from '../utils/dates'
import { issueLabel } from '../utils/issues'
import { itemTitle } from '../utils/loans'

const PAGE_SIZE = 50

/** Staff: every book and magazine issue with people waiting, longest wait first. */
export function QueuesPage() {
  const { t } = useTranslation()
  const { library } = useLibrary()
  const libraryName = library?.branding.name
  const [search, setSearch] = useState('')
  const [q] = useDebouncedValue(search.trim(), 300)
  const [open, setOpen] = useState<QueueSummary | null>(null)
  const [page, setPage] = useState(1)
  const { data, reload } = useApiData(
    () => loansApi.queues(q, page),
    `${q}|${page}`,
    { refreshOnFocus: true },
  )
  const lines = data?.results ?? null
  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1

  return (
    <Stack py="md">
      <div>
        <Title order={2}>{t('queues.title')}</Title>
        <Text c="dimmed">{libraryName}</Text>
      </div>
      <Text size="sm" c="dimmed">
        {t('line.staffHint')}
      </Text>
      <TextInput
        leftSection={<SearchIcon />}
        placeholder={t('queues.search')}
        aria-label={t('queues.search')}
        value={search}
        onChange={(e) => {
          setSearch(e.currentTarget.value)
          setPage(1)
        }}
      />

      {lines === null ? (
        <Loader />
      ) : lines.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {q ? t('queues.noResults') : t('queues.empty')}
        </Text>
      ) : (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3, lg: 4 }} spacing="lg">
          {lines.map((line) => (
            <QueueCard
              key={`${line.item.kind}-${line.item.issue_id ?? line.item.id}`}
              line={line}
              onOpen={() => setOpen(line)}
            />
          ))}
        </SimpleGrid>
      )}
      {pages > 1 && (
        <Pagination value={page} onChange={setPage} total={pages} style={{ alignSelf: 'center' }} />
      )}

      {open && (
        <QueueModal
          kind={open.item.kind}
          itemId={open.item.kind === 'book' ? open.item.id : (open.item.issue_id ?? 0)}
          title={itemTitle(open, t)}
          onClose={() => setOpen(null)}
          onChange={reload}
        />
      )}
    </Stack>
  )
}

function QueueCard({ line, onOpen }: { line: QueueSummary; onOpen: () => void }) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const { copies } = line
  const copyParts = [
    t('queues.free', { count: copies.free }),
    t('queues.onLoan', { count: copies.on_loan }),
    copies.awaiting_pickup > 0 && t('queues.awaitingPickup', { count: copies.awaiting_pickup }),
    copies.unavailable > 0 && t('queues.unavailable', { count: copies.unavailable }),
  ].filter(Boolean)

  return (
    <UnstyledButton
      onClick={onOpen}
      aria-label={t('queues.open', { title: itemTitle(line, t) })}
      style={{ display: 'block', width: '100%', height: '100%' }}
    >
      <Card className="hub-lift" p="sm" h="100%">
        <Group align="flex-start" wrap="nowrap" gap="md">
          <div style={{ width: 72, flexShrink: 0 }}>
            <BookCover src={line.item.cover_url} title={line.item.title} />
          </div>
          <Stack gap={6} style={{ flex: 1, minWidth: 0 }}>
            <Badge size="sm" variant="light" color={line.item.kind === 'book' ? 'hub' : 'lilac'}>
              {line.item.kind === 'book'
                ? t('queues.book')
                : t('queues.issue', { label: issueLabel(line.item.detail, t) })}
            </Badge>
            <Text fw={700} lineClamp={2} lh={1.25}>
              {line.item.title}
            </Text>
            <Group gap={6} wrap="nowrap">
              <ClockIcon size={16} />
              <Text fw={800} c="lilac">
                {t('queues.waiting', { count: line.waiting })}
              </Text>
            </Group>
            <Text size="sm" c="dimmed">
              {t('queues.since', { date: shortDate(line.waiting_since.slice(0, 10), language) })}
            </Text>
            <Text size="sm">{copyParts.join(' · ')}</Text>
            {line.next_due && (
              <Text size="sm">
                {t('queues.nextDue', { date: shortDate(line.next_due, language) })}
              </Text>
            )}
            {copies.free > 0 && (
              <Alert color="yellow" p={6}>
                <Text size="xs">{t('queues.freeButBlocked')}</Text>
              </Alert>
            )}
          </Stack>
        </Group>
      </Card>
    </UnstyledButton>
  )
}
