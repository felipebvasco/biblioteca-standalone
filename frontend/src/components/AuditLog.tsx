import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Pagination,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  VisuallyHidden,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { Fragment, useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { AuditCategory, AuditFilters, AuditRow } from '../api/audit'
import type { Page } from '../api/catalog'
import { ApiError } from '../api/client'
import { useApiData } from '../hooks/useApiData'
import { fullDate } from '../utils/dates'
import { DateField } from './DateField'
import { ChevronDownIcon, SearchIcon } from './icons'

const PAGE_SIZE = 50
// A name is searched once typing pauses, from 3 letters: each search is a recorded look at the
// log, so the letters typed on the way must not each become one.
const SEARCH_DELAY_MS = 700
const SEARCH_MIN_LENGTH = 3
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

interface Props {
  load: (filters: AuditFilters) => Promise<Page<AuditRow>>
  loadOptions: () => Promise<{ categories: AuditCategory[] }>
  /** The cache key of what is shown (e.g. the library), so switching reloads. */
  scope: string
  /** Library view: filter by person and per-action menu. Platform view: library column. */
  platform?: boolean
}

function ActorCell({ row }: { row: AuditRow }) {
  const { t } = useTranslation()
  if (!row.actor) {
    return (
      <Stack gap={2} align="flex-start">
        <Text size="sm" c="dimmed">
          {t('audit.system')}
        </Text>
        <Badge variant="light" color="gray" size="sm">
          {t('audit.automatic')}
        </Badge>
      </Stack>
    )
  }
  return (
    <Stack gap={2} align="flex-start">
      <Text size="sm">{row.actor.name}</Text>
      {row.actor.role && row.actor.id !== null && (
        <Badge variant="light" color={row.actor.role === 'member' ? 'pink' : 'lilac'} size="sm">
          {t(`audit.role.${row.actor.role}`)}
        </Badge>
      )}
    </Stack>
  )
}

/**
 * The audit log: who did what and when, newest first, read-only. The same view serves a
 * library (owners and managers) and the platform admin (platform events only).
 */
export function AuditLog({ load, loadOptions, scope, platform = false }: Props) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [category, setCategory] = useState('')
  const [action, setAction] = useState('')
  const [person, setPerson] = useState('')
  const [debouncedPerson] = useDebouncedValue(person.trim(), SEARCH_DELAY_MS)
  const searched = debouncedPerson.length >= SEARCH_MIN_LENGTH ? debouncedPerson : ''
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  // A new search starts on page 1, when it is actually sent (not on every letter).
  const [lastSearched, setLastSearched] = useState(searched)
  if (searched !== lastSearched) {
    setLastSearched(searched)
    setPage(1)
    setOpen(null)
  }

  // Half-typed dates are not sent, nor an end before the start (the field says why): the list
  // keeps the last complete filter.
  const startDate = ISO_DATE.test(start) ? start : ''
  const endDate = ISO_DATE.test(end) && !(startDate && end < startDate) ? end : ''
  const filters: AuditFilters = {
    start: startDate,
    end: endDate,
    category,
    action,
    person: platform ? '' : searched,
    page,
  }
  const columns = platform ? 8 : 7
  const key = JSON.stringify([scope, filters])
  const { data: result } = useApiData(
    () =>
      load(filters).then(
        (rows) => ({ key, rows, error: null }),
        (error: unknown) => ({ key, rows: null, error }),
      ),
    key,
  )
  // Rows of another filter are never shown while the new ones load.
  const fresh = result?.key === key ? result : null
  const { data: options, error: optionsError } = useApiData(loadOptions, scope)
  const categories = options?.categories ?? []
  const actions = categories.find((c) => c.value === category)?.actions ?? []

  function change<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value)
      setPage(1)
      setOpen(null)
    }
  }
  const filtered = Boolean(start || end || category || action || person)

  function clear() {
    setStart('')
    setEnd('')
    setCategory('')
    setAction('')
    setPerson('')
    setPage(1)
    setOpen(null)
  }

  const rows = fresh?.rows

  return (
    <Stack gap="md">
      <Card padding="md">
        <Group align="flex-end" gap="sm" wrap="wrap">
          <DateField
            label={t('audit.from')}
            value={start}
            onChange={change(setStart)}
            w={{ base: '100%', xs: 150 }}
          />
          <DateField
            label={t('audit.to')}
            value={end}
            onChange={change(setEnd)}
            min={ISO_DATE.test(start) ? start : undefined}
            w={{ base: '100%', xs: 150 }}
          />
          <Select
            label={t('audit.category')}
            placeholder={t('audit.allCategories')}
            data={categories.map((c) => ({ value: c.value, label: c.label }))}
            value={category || null}
            onChange={(value) => {
              change(setCategory)(value ?? '')
              setAction('')
            }}
            clearable
            w={{ base: '100%', sm: 250 }}
          />
          {!platform && (
            <Select
              label={t('audit.action')}
              placeholder={category ? t('audit.allActionsInCategory') : t('audit.allActions')}
              data={actions}
              value={action || null}
              onChange={(value) => change(setAction)(value ?? '')}
              disabled={!category}
              clearable
              w={{ base: '100%', sm: 250 }}
            />
          )}
          {!platform && (
            <TextInput
              label={t('audit.person')}
              placeholder={t('audit.personPlaceholder')}
              leftSection={<SearchIcon size={16} />}
              value={person}
              onChange={(event) => setPerson(event.currentTarget.value)}
              description={
                person.trim() && person.trim().length < SEARCH_MIN_LENGTH
                  ? t('audit.personMin', { count: SEARCH_MIN_LENGTH })
                  : undefined
              }
              style={{ flex: '1 1 220px' }}
            />
          )}
          <Button variant="default" onClick={clear} disabled={!filtered}>
            {t('audit.clear')}
          </Button>
        </Group>
      </Card>

      {optionsError ? <Alert color="yellow">{t('audit.optionsError')}</Alert> : null}
      {fresh?.error ? (
        <Alert color="red">
          {fresh.error instanceof ApiError ? fresh.error.message : t('errors.unexpected')}
        </Alert>
      ) : null}
      {!fresh && <Loader aria-label={t('audit.loading')} />}

      {rows && (
        <>
          <Text size="sm" c="dimmed">
            {t('audit.count', {
              count: rows.count,
              formatted: new Intl.NumberFormat(language).format(rows.count),
            })}
          </Text>
          {rows.count === 0 ? (
            <Card padding="lg">
              <Text c="dimmed">{filtered ? t('audit.noneFiltered') : t('audit.none')}</Text>
            </Card>
          ) : (
            <Card padding="sm">
              <Table.ScrollContainer minWidth={860}>
                <Table verticalSpacing="sm">
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th w={120}>{t('audit.colWhen')}</Table.Th>
                      <Table.Th>{t('audit.colWho')}</Table.Th>
                      <Table.Th>{t('audit.colAction')}</Table.Th>
                      {platform && <Table.Th>{t('audit.colLibrary')}</Table.Th>}
                      <Table.Th>{t('audit.colAbout')}</Table.Th>
                      <Table.Th>{t('audit.colDetails')}</Table.Th>
                      <Table.Th w={130}>{t('audit.colIp')}</Table.Th>
                      <Table.Th w={44}>
                        <VisuallyHidden>{t('audit.colOpen')}</VisuallyHidden>
                      </Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {rows.results.map((row) => {
                      const expanded = open === row.id
                      const detailsId = `audit-details-${row.id}`
                      return (
                        <Fragment key={row.id}>
                          <Table.Tr
                            bg={expanded ? 'var(--mantine-color-default-hover)' : undefined}
                          >
                            <Table.Td>
                              <Text size="sm">
                                {fullDate(row.created_at.slice(0, 10), language)}
                              </Text>
                              <Text size="xs" c="dimmed">
                                {row.created_at.slice(11, 19)}
                              </Text>
                            </Table.Td>
                            <Table.Td>
                              <ActorCell row={row} />
                            </Table.Td>
                            <Table.Td>
                              <Text size="sm" fw={700}>
                                {row.action_label}
                              </Text>
                            </Table.Td>
                            {platform && (
                              <Table.Td>
                                <Text size="sm">{row.library || '—'}</Text>
                              </Table.Td>
                            )}
                            <Table.Td>
                              {/* The library itself is already in its own column. */}
                              <Text size="sm">
                                {(platform && row.target === row.library ? '' : row.target) || '—'}
                              </Text>
                            </Table.Td>
                            <Table.Td>
                              <Text size="sm" c="dimmed" lineClamp={2}>
                                {row.summary || '—'}
                              </Text>
                            </Table.Td>
                            <Table.Td>
                              <Text size="xs">{row.ip || '—'}</Text>
                            </Table.Td>
                            <Table.Td>
                              <ActionIcon
                                variant="subtle"
                                aria-expanded={expanded}
                                aria-controls={expanded ? detailsId : undefined}
                                aria-label={
                                  expanded ? t('audit.hideDetails') : t('audit.showDetails')
                                }
                                onClick={() => setOpen(expanded ? null : row.id)}
                                style={{
                                  transform: expanded ? 'rotate(180deg)' : undefined,
                                  transition: 'transform 150ms',
                                }}
                              >
                                <ChevronDownIcon />
                              </ActionIcon>
                            </Table.Td>
                          </Table.Tr>
                          {expanded && (
                            <Table.Tr id={detailsId} bg="var(--mantine-color-default-hover)">
                              <Table.Td colSpan={columns}>
                                <SimpleGrid
                                  cols={{ base: 1, sm: 2 }}
                                  spacing="xs"
                                  verticalSpacing={4}
                                >
                                  {row.details.map((line, index) => (
                                    <Text size="sm" key={index}>
                                      {line.label && <b>{line.label}: </b>}
                                      {line.value}
                                    </Text>
                                  ))}
                                  {row.browser && (
                                    <Text size="sm">
                                      <b>{t('audit.browser')}: </b>
                                      {row.browser}
                                    </Text>
                                  )}
                                  <Text size="sm">
                                    <b>{t('audit.recordNumber')}: </b>
                                    {row.id}
                                  </Text>
                                </SimpleGrid>
                              </Table.Td>
                            </Table.Tr>
                          )}
                        </Fragment>
                      )
                    })}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
              {rows.count > PAGE_SIZE && (
                <Group justify="center" mt="md">
                  <Pagination
                    total={Math.ceil(rows.count / PAGE_SIZE)}
                    value={page}
                    onChange={(value) => {
                      setPage(value)
                      setOpen(null)
                    }}
                  />
                </Group>
              )}
            </Card>
          )}
        </>
      )}
    </Stack>
  )
}
