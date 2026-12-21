import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import { JoinLibrary } from '../components/JoinLibrary'
import { MyBlocks } from '../components/MyBlocks'

import {
  AGE_RATINGS,
  catalogApi,
  magazinesApi,
  type BookSummary,
  type MagazineSummary,
} from '../api/catalog'
import { AgeRatingBadge } from '../components/AgeRatingBadge'
import { BookCover } from '../components/BookCover'
import { LockIcon, PlusIcon, SearchIcon } from '../components/icons'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { memberRule } from '../utils/loanRules'

type Kind = 'books' | 'magazines'

/** Items per library in the "Todas" view; "Ver todos" opens the rest. */
const PREVIEW_SIZE = 8

interface LibraryBlock {
  id: number
  name: string
  count: number
  results: (BookSummary | MagazineSummary)[]
}

/**
 * A library's catalog, open to anyone logged in so people can choose a library.
 * Books and magazines are listed separately; the choice stays in the URL (?type=magazines)
 * so coming back from a magazine returns to the magazines. Members of 2+ libraries get
 * chips to switch library, or see all of them (?all=1) in one block per library.
 */
export function CatalogPage() {
  const { t } = useTranslation()
  const libraryId = Number(useParams().libraryId)
  const [params, setParams] = useSearchParams()
  const kind: Kind = params.get('type') === 'magazines' ? 'magazines' : 'books'
  const navigate = useNavigate()
  const { user } = useAuth()
  const memberships = user?.memberships ?? []
  const multi = memberships.length >= 2
  const showAll = multi && params.get('all') === '1'
  const [search, setSearch] = useState('')
  const [q] = useDebouncedValue(search.trim(), 300)
  const [genre, setGenre] = useState<string | null>(null)
  const [ageMax, setAgeMax] = useState<string | null>(null)
  const [available, setAvailable] = useState(false)
  const [inactive, setInactive] = useState(false)
  const [page, setPage] = useState(1)

  const filters = { q, genre, age_max: ageMax, available, inactive, page }
  const { data, error } = useApiData<CatalogData>(
    () =>
      kind === 'books'
        ? catalogApi.books(libraryId, filters).then((r) => ({ ...r, kind: 'books' as const }))
        : magazinesApi.list(libraryId, filters).then((r) => ({ ...r, kind: 'magazines' as const })),
    JSON.stringify([libraryId, kind, filters]),
  )
  const { data: genres } = useApiData(() => catalogApi.genres(libraryId), String(libraryId))
  // Every library of the person with the same search: counts for the chips, blocks for "Todas".
  const overviewFilters = { q, genre, age_max: ageMax, available, page: 1 }
  const { data: blocks } = useApiData<LibraryBlock[] | null>(
    () =>
      multi
        ? Promise.all(
            memberships.map(async (m) => {
              const page =
                kind === 'books'
                  ? await catalogApi.books(m.library_id, overviewFilters)
                  : await magazinesApi.list(m.library_id, overviewFilters)
              return { id: m.library_id, name: m.library_name, count: page.count, results: page.results }
            }),
          )
        : Promise.resolve(null),
    JSON.stringify([memberships.map((m) => m.library_id), kind, overviewFilters]),
  )

  /** Another library (or all of them), keeping the search, the filters and the type. */
  function pickLibrary(id: number | 'all') {
    const query = new URLSearchParams()
    if (kind === 'magazines') query.set('type', 'magazines')
    if (id === 'all') query.set('all', '1')
    const target = id === 'all' ? libraryId : id
    setPage(1)
    void navigate(`/libraries/${target}/catalog${query.size ? `?${query}` : ''}`)
  }

  // Any filter change starts again from the first page.
  function change<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value)
      setPage(1)
    }
  }

  if (error) return <Alert color="red">{t('libraries.notAvailable')}</Alert>

  const isStaff = !showAll && (data?.library.is_staff ?? false)
  const pages = data ? Math.max(1, Math.ceil(data.count / 24)) : 1

  return (
    <Stack py="md">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>{t('catalog.title')}</Title>
          <Text c="dimmed">
            {showAll ? t('catalog.allLibraries') : (data?.library.name ?? ' ')}
          </Text>
        </div>
        {isStaff && (
          <Button
            component={Link}
            to={
              kind === 'books'
                ? `/library/${libraryId}/catalog/new`
                : `/library/${libraryId}/magazines/new`
            }
            leftSection={<PlusIcon />}
          >
            {t(kind === 'books' ? 'catalog.add' : 'magazines.add')}
          </Button>
        )}
      </Group>

      {!showAll && <JoinLibrary libraryId={libraryId} />}
      <MyBlocks libraryId={showAll ? undefined : libraryId} />

      <SegmentedControl
        fullWidth
        size="md"
        value={kind}
        onChange={(value) => {
          const next: Record<string, string> = value === 'magazines' ? { type: 'magazines' } : {}
          if (showAll) next.all = '1'
          setParams(next, { replace: true })
          setPage(1)
        }}
        data={[
          { value: 'books', label: t('catalog.books') },
          { value: 'magazines', label: t('catalog.magazines') },
        ]}
        aria-label={t('catalog.kind')}
      />

      <Card>
        <Stack gap="sm">
          <TextInput
            leftSection={<SearchIcon />}
            placeholder={t(
              kind === 'books' ? 'catalog.searchPlaceholder' : 'magazines.searchPlaceholder',
            )}
            aria-label={t(
              kind === 'books' ? 'catalog.searchPlaceholder' : 'magazines.searchPlaceholder',
            )}
            value={search}
            onChange={(e) => {
              setSearch(e.currentTarget.value)
              setPage(1)
            }}
          />
          <Group grow preventGrowOverflow={false} wrap="wrap" align="center">
            <Select
              label={t('catalog.genre')}
              placeholder={t('catalog.allGenres')}
              data={(genres ?? []).map((g) => ({ value: String(g.id), label: g.name }))}
              value={genre}
              onChange={change(setGenre)}
              clearable
              searchable
            />
            <Select
              label={t('catalog.ageFilter')}
              placeholder={t('catalog.allAges')}
              data={AGE_RATINGS.map((r) => ({ value: r, label: t(`catalog.ageUpTo.${r}`) }))}
              value={ageMax}
              onChange={change(setAgeMax)}
              clearable
            />
          </Group>
          <Group gap="lg">
            <Switch
              label={t('catalog.availableOnly')}
              checked={available}
              onChange={(e) => change(setAvailable)(e.currentTarget.checked)}
            />
            {isStaff && (
              <Switch
                label={t('catalog.showInactive')}
                checked={inactive}
                onChange={(e) => change(setInactive)(e.currentTarget.checked)}
              />
            )}
          </Group>
        </Stack>
      </Card>

      {multi && (
        <Group gap="xs" role="group" aria-label={t('catalog.libraryFilter')}>
          {[{ id: 'all' as const, name: t('myLoans.allLibraries') }, ...(blocks ?? [])].map(
            (library) => {
              const active = library.id === 'all' ? showAll : !showAll && library.id === libraryId
              const count =
                library.id === 'all'
                  ? (blocks ?? []).reduce((sum, b) => sum + b.count, 0)
                  : (library as LibraryBlock).count
              return (
                <Button
                  key={library.id}
                  radius="xl"
                  size="sm"
                  variant={active ? 'filled' : 'default'}
                  aria-pressed={active}
                  onClick={() => pickLibrary(library.id)}
                  rightSection={
                    blocks && (
                      <Badge size="sm" variant={active ? 'white' : 'light'} circle>
                        {count}
                      </Badge>
                    )
                  }
                >
                  {library.name}
                </Button>
              )
            },
          )}
        </Group>
      )}

      {showAll ? (
        blocks === null ? (
          <Loader />
        ) : (
          <Stack gap="xl">
            {blocks.map((block) => (
              <Stack key={block.id} gap="sm" component="section" aria-label={block.name}>
                <Group justify="space-between" align="baseline">
                  <div>
                    <Title order={3} size="h4">
                      {block.name}
                    </Title>
                    <Text size="sm" c="dimmed">
                      {t(kind === 'books' ? 'catalog.count' : 'magazines.count', {
                        count: block.count,
                      })}
                    </Text>
                  </div>
                  {block.count > PREVIEW_SIZE && (
                    <Button variant="subtle" size="sm" onClick={() => pickLibrary(block.id)}>
                      {t('catalog.seeAll', { count: block.count })}
                    </Button>
                  )}
                </Group>
                {block.count === 0 ? (
                  <Text c="dimmed" size="sm">
                    {t('catalog.nothingHere')}
                  </Text>
                ) : (
                  <SimpleGrid cols={{ base: 2, xs: 3, sm: 4, lg: 6 }} spacing="lg">
                    {block.results.slice(0, PREVIEW_SIZE).map((item) =>
                      kind === 'books' ? (
                        <BookCard key={item.id} book={item as BookSummary} libraryId={block.id} />
                      ) : (
                        <MagazineCard
                          key={item.id}
                          magazine={item as MagazineSummary}
                          libraryId={block.id}
                        />
                      ),
                    )}
                  </SimpleGrid>
                )}
              </Stack>
            ))}
          </Stack>
        )
      ) : data === null || data.kind !== kind ? (
        <Loader />
      ) : data.results.length === 0 ? (
        <Text c="dimmed" ta="center" py="xl">
          {q || genre || ageMax || available
            ? t('catalog.noResults')
            : t(kind === 'books' ? 'catalog.empty' : 'magazines.empty')}
        </Text>
      ) : (
        <>
          <Text size="sm" c="dimmed">
            {t(kind === 'books' ? 'catalog.count' : 'magazines.count', { count: data.count })}
          </Text>
          <SimpleGrid cols={{ base: 2, xs: 3, sm: 4, lg: 6 }} spacing="lg">
            {data.kind === 'books'
              ? data.results.map((book) => (
                  <BookCard key={book.id} book={book} libraryId={libraryId} />
                ))
              : data.results.map((magazine) => (
                  <MagazineCard key={magazine.id} magazine={magazine} libraryId={libraryId} />
                ))}
          </SimpleGrid>
          {pages > 1 && (
            <Group justify="center">
              <Pagination total={pages} value={page} onChange={setPage} radius="xl" />
            </Group>
          )}
        </>
      )}
    </Stack>
  )
}

type CatalogData =
  | (Awaited<ReturnType<typeof catalogApi.books>> & { kind: 'books' })
  | (Awaited<ReturnType<typeof magazinesApi.list>> & { kind: 'magazines' })

/** Availability line, or the age label for minors. */
function Availability({ item }: { item: BookSummary | MagazineSummary }) {
  const { t } = useTranslation()
  if (item.age_restricted) {
    return (
      <Group gap={4} wrap="nowrap" c="red">
        <LockIcon size={14} />
        <Text size="xs" fw={700}>
          {t('catalog.ageRestricted')}
        </Text>
      </Group>
    )
  }
  if (item.loan_rule?.local_only) {
    return (
      <Text size="xs" fw={700} c="dimmed">
        {t('rules.readHere')}
      </Text>
    )
  }
  const rule = memberRule(item.loan_rule, t)
  return (
    <>
      <Text size="xs" fw={700} c={item.copies_available > 0 ? 'green' : 'dimmed'}>
        {item.copies_available > 0
          ? t('catalog.available', { available: item.copies_available, total: item.copies_total })
          : t('catalog.unavailable')}
      </Text>
      {rule && (
        <Text size="xs" c="dimmed">
          {rule}
        </Text>
      )}
    </>
  )
}

/** "Consulta local": the item is not lent. */
function LocalOnlyBadge({ item }: { item: BookSummary | MagazineSummary }) {
  const { t } = useTranslation()
  if (!item.loan_rule?.local_only) return null
  return (
    <Badge color="yellow" size="sm">
      {t('rules.localBadge')}
    </Badge>
  )
}

function MagazineCard({ magazine, libraryId }: { magazine: MagazineSummary; libraryId: number }) {
  const { t } = useTranslation()
  return (
    <Card
      component={Link}
      to={`/libraries/${libraryId}/magazines/${magazine.id}`}
      className="hub-lift"
      p="sm"
      style={{ opacity: magazine.is_active ? 1 : 0.6 }}
    >
      <Stack gap={6}>
        <BookCover src={magazine.cover_url} title={magazine.title} />
        <Group gap={6} mt={4}>
          <AgeRatingBadge rating={magazine.age_rating} />
          <LocalOnlyBadge item={magazine} />
          {!magazine.is_active && (
            <Badge color="gray" size="sm">
              {t('catalog.inactive')}
            </Badge>
          )}
        </Group>
        <Text fw={700} lineClamp={2} lh={1.25}>
          {magazine.title}
        </Text>
        <Text size="sm" c="dimmed">
          {t('magazines.issuesCount', { count: magazine.issues_count })}
        </Text>
        <Availability item={magazine} />
      </Stack>
    </Card>
  )
}

function BookCard({ book, libraryId }: { book: BookSummary; libraryId: number }) {
  const { t } = useTranslation()
  return (
    <Card
      component={Link}
      to={`/libraries/${libraryId}/catalog/${book.id}`}
      className="hub-lift"
      p="sm"
      style={{ opacity: book.is_active ? 1 : 0.6 }}
    >
      <Stack gap={6}>
        <BookCover src={book.cover_url} title={book.title} />
        <Group gap={6} mt={4}>
          <AgeRatingBadge rating={book.age_rating} />
          <LocalOnlyBadge item={book} />
          {!book.is_active && (
            <Badge color="gray" size="sm">
              {t('catalog.inactive')}
            </Badge>
          )}
        </Group>
        <Text fw={700} lineClamp={2} lh={1.25}>
          {book.title}
        </Text>
        {book.authors && (
          <Text size="sm" c="dimmed" lineClamp={1}>
            {book.authors.replaceAll(';', ',')}
          </Text>
        )}
        <Availability item={book} />
      </Stack>
    </Card>
  )
}
