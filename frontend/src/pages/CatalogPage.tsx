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
import { Link, useSearchParams } from 'react-router'

import {
  AGE_RATINGS,
  catalogApi,
  magazinesApi,
  type BookSummary,
  type MagazineSummary,
} from '../api/catalog'
import { AgeRatingBadge } from '../components/AgeRatingBadge'
import { BecomeMember } from '../components/BecomeMember'
import { BookCover } from '../components/BookCover'
import { LockIcon, PlusIcon, SearchIcon } from '../components/icons'
import { MyBlocks } from '../components/MyBlocks'
import { useApiData } from '../hooks/useApiData'
import { memberRule } from '../utils/loanRules'

type Kind = 'books' | 'magazines'

/**
 * The library's catalog. Books and magazines are listed separately; the choice stays in the
 * URL (?type=magazines) so coming back from a magazine returns to the magazines.
 */
export function CatalogPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const kind: Kind = params.get('type') === 'magazines' ? 'magazines' : 'books'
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
        ? catalogApi.books(filters).then((r) => ({ ...r, kind: 'books' as const }))
        : magazinesApi.list(filters).then((r) => ({ ...r, kind: 'magazines' as const })),
    JSON.stringify([kind, filters]),
  )
  const { data: genres } = useApiData(() => catalogApi.genres())
  // Any filter change starts again from the first page.
  function change<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value)
      setPage(1)
    }
  }

  if (error) return <Alert color="red">{t('libraries.notAvailable')}</Alert>

  const isStaff = data?.library.is_staff ?? false
  const pages = data ? Math.max(1, Math.ceil(data.count / 24)) : 1

  return (
    <Stack py="md">
      <Group justify="space-between" align="flex-end">
        <div>
          <Title order={2}>{t('catalog.title')}</Title>
          <Text c="dimmed">{data?.library.name ?? ' '}</Text>
        </div>
        {isStaff && (
          <Button
            component={Link}
            to={kind === 'books' ? '/staff/catalog/new' : '/staff/magazines/new'}
            leftSection={<PlusIcon />}
          >
            {t(kind === 'books' ? 'catalog.add' : 'magazines.add')}
          </Button>
        )}
      </Group>

      <BecomeMember />
      <MyBlocks />

      <SegmentedControl
        fullWidth
        size="md"
        value={kind}
        onChange={(value) => {
          setParams(value === 'magazines' ? { type: 'magazines' } : {}, { replace: true })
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

      {data === null || data.kind !== kind ? (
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
            {data.count_capped
              ? t('catalog.countCapped', { count: data.count })
              : t(kind === 'books' ? 'catalog.count' : 'magazines.count', { count: data.count })}
          </Text>
          <SimpleGrid cols={{ base: 2, xs: 3, sm: 4, lg: 6 }} spacing="lg">
            {data.kind === 'books'
              ? data.results.map((book) => <BookCard key={book.id} book={book} />)
              : data.results.map((magazine) => (
                  <MagazineCard key={magazine.id} magazine={magazine} />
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

function MagazineCard({ magazine }: { magazine: MagazineSummary }) {
  const { t } = useTranslation()
  return (
    <Card
      component={Link}
      to={`/magazines/${magazine.id}`}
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

function BookCard({ book }: { book: BookSummary }) {
  const { t } = useTranslation()
  return (
    <Card
      component={Link}
      to={`/catalog/${book.id}`}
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
