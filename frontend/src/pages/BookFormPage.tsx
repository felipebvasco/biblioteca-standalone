import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  MultiSelect,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { DateField } from '../components/DateField'
import { MONEY_INPUT } from '../utils/money'
import {
  ACQUISITIONS,
  AGE_RATINGS,
  LOOKUP_FIELDS,
  catalogApi,
  type Acquisition,
  type AgeRating,
  type Book,
  type BookInput,
  type IsbnLookup,
  type LookupField,
} from '../api/catalog'
import { useAuth } from '../auth/useAuth'
import { BookCover } from '../components/BookCover'
import { NewGenreModal } from '../components/NewGenreModal'
import { ArrowLeftIcon, BarcodeIcon, SearchIcon } from '../components/icons'
import { RuleProfilePicker } from '../components/RuleProfilePicker'
import { useApiData } from '../hooks/useApiData'

interface FormValues {
  isbn: string
  title: string
  subtitle: string
  authors: string
  publisher: string
  year: number | string
  edition: string
  pages: number | string
  language: string
  synopsis: string
  age_rating: string
  genres: string[]
  shelf_location: string
  classification: string
  replacement_value: number | string
  /** Profile id as text; '' for the library's general rule. */
  rule_profile: string
  copies: number | string
  acquisition: Acquisition
  acquired_on: string
}

const EMPTY: FormValues = {
  isbn: '',
  title: '',
  subtitle: '',
  authors: '',
  publisher: '',
  year: '',
  edition: '',
  pages: '',
  language: '',
  synopsis: '',
  age_rating: '',
  genres: [],
  shelf_location: '',
  classification: '',
  replacement_value: '',
  rule_profile: '',
  copies: 1,
  acquisition: 'purchase',
  acquired_on: '',
}

function fromBook(book: Book): FormValues {
  return {
    ...EMPTY,
    isbn: book.isbn,
    title: book.title,
    subtitle: book.subtitle,
    authors: book.authors,
    publisher: book.publisher,
    year: book.year ?? '',
    edition: book.edition,
    pages: book.pages ?? '',
    language: book.language,
    synopsis: book.synopsis,
    age_rating: book.age_rating,
    genres: book.genres.map((g) => String(g.id)),
    shelf_location: book.shelf_location,
    classification: book.classification,
    replacement_value: book.replacement_value === null ? '' : Number(book.replacement_value),
    rule_profile: book.rule_profile === null ? '' : String(book.rule_profile),
  }
}

/** Register a book (starting from its ISBN) or edit one. Staff only. */
export function BookFormPage() {
  const params = useParams()
  const libraryId = Number(params.libraryId)
  const bookId = params.bookId ? Number(params.bookId) : null
  const { data: book } = useApiData(
    () => (bookId ? catalogApi.book(libraryId, bookId) : Promise.resolve(null)),
    `${libraryId}/${bookId}`,
  )
  if (bookId && !book) return <Loader />
  return <BookForm key={bookId ?? 'new'} libraryId={libraryId} book={book} />
}

function BookForm({ libraryId, book }: { libraryId: number; book: Book | null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { user } = useAuth()
  const role = user?.staff_roles.find((s) => s.library_id === libraryId)?.role
  const canAddGenres = role === 'owner' || role === 'manager'
  const { data: genres, reload: reloadGenres } = useApiData(
    () => catalogApi.genres(libraryId),
    String(libraryId),
  )

  const [lookup, setLookup] = useState<IsbnLookup | null>(null)
  const [lookupError, setLookupError] = useState<string | null>(null)
  const [searching, setSearching] = useState(false)
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [genreModal, setGenreModal] = useState(false)

  const form = useForm<FormValues>({
    initialValues: book ? fromBook(book) : EMPTY,
    validate: {
      title: (value) => (value.trim() ? null : t('validation.required')),
      age_rating: (value) => (value ? null : t('catalog.ageRequired')),
    },
  })

  async function search() {
    const isbn = form.values.isbn.trim()
    if (!isbn) return
    setSearching(true)
    setLookupError(null)
    setLookup(null)
    try {
      const result = await catalogApi.lookupIsbn(libraryId, isbn)
      setLookup(result)
      const filled: Partial<FormValues> = { isbn: result.isbn }
      for (const field of LOOKUP_FIELDS) {
        const value = result[field]
        if (value !== undefined && value !== null) filled[field] = value as never
      }
      if (result.suggested_genre_ids?.length) {
        filled.genres = result.suggested_genre_ids.map(String)
      }
      form.setValues(filled)
    } catch (err) {
      setLookupError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setSearching(false)
    }
  }

  async function submit(values: FormValues) {
    setSaving(true)
    setFormError(null)
    const data: BookInput = {
      isbn: values.isbn.trim(),
      title: values.title.trim(),
      subtitle: values.subtitle.trim(),
      authors: values.authors.trim(),
      publisher: values.publisher.trim(),
      year: values.year === '' ? null : Number(values.year),
      edition: values.edition.trim(),
      pages: values.pages === '' ? null : Number(values.pages),
      language: values.language.trim(),
      synopsis: values.synopsis.trim(),
      age_rating: values.age_rating as AgeRating,
      genres: values.genres.map(Number),
      shelf_location: values.shelf_location.trim(),
      classification: values.classification.trim(),
      replacement_value: values.replacement_value === '' ? null : Number(values.replacement_value),
      rule_profile: values.rule_profile === '' ? null : Number(values.rule_profile),
    }
    try {
      const saved = book
        ? await catalogApi.updateBook(libraryId, book.id, data)
        : await catalogApi.createBook(libraryId, {
            ...data,
            cover_token: lookup?.cover_token ?? '',
            copies: Number(values.copies) || 0,
            acquisition: values.acquisition,
            acquired_on: values.acquired_on || null,
          })
      notifications.show({
        color: 'green',
        message: t(book ? 'catalog.saved' : 'catalog.created', { title: saved.title }),
      })
      void navigate(`/libraries/${libraryId}/catalog/${saved.id}`)
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
      } else {
        setFormError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    } finally {
      setSaving(false)
    }
  }

  /** Label with the service the value came from, while it still holds the looked-up value. */
  function label(field: LookupField, required = false): ReactNode {
    const source = lookup?.sources?.[field]
    const unchanged = source && String(form.values[field]) === String(lookup?.[field] ?? '')
    return (
      <Group gap={6} component="span" wrap="nowrap">
        <span>
          {t(`catalog.fields.${field}`)}
          {required && <span style={{ color: 'var(--mantine-color-error)' }}> *</span>}
        </span>
        {unchanged && (
          <Badge size="xs" variant="light" color="lilac" component="span">
            {source}
          </Badge>
        )}
      </Group>
    )
  }

  const genreOptions = (genres ?? []).map((g) => ({ value: String(g.id), label: g.name }))
  const coverSrc = lookup?.cover_token
    ? catalogApi.stashedCoverUrl(libraryId, lookup.cover_token)
    : book?.cover_url
  const backTo = book
    ? `/libraries/${libraryId}/catalog/${book.id}`
    : `/libraries/${libraryId}/catalog`

  return (
    <Stack py="md">
      <Anchor component={Link} to={backTo} size="sm">
        <Group gap={4}>
          <ArrowLeftIcon size={16} />
          {t(book ? 'catalog.backToBook' : 'catalog.back')}
        </Group>
      </Anchor>
      <Title order={2}>{t(book ? 'catalog.editTitle' : 'catalog.addTitle')}</Title>

      <form onSubmit={form.onSubmit((values) => void submit(values))} noValidate>
        <Stack>
          {!book && (
            <Card>
              <Stack gap="sm">
                <Group gap="xs">
                  <BarcodeIcon />
                  <Title order={4}>{t('catalog.lookupTitle')}</Title>
                </Group>
                <Text size="sm" c="dimmed">
                  {t('catalog.lookupHint')}
                </Text>
                <Group align="flex-start" wrap="nowrap">
                  <TextInput
                    style={{ flex: 1 }}
                    aria-label={t('catalog.fields.isbn')}
                    placeholder="978-85-359-1484-9"
                    inputMode="numeric"
                    {...form.getInputProps('isbn')}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        void search()
                      }
                    }}
                  />
                  <Button
                    leftSection={<SearchIcon />}
                    loading={searching}
                    onClick={() => void search()}
                  >
                    {t('catalog.lookup')}
                  </Button>
                </Group>
                {lookupError && <Alert color="yellow">{lookupError}</Alert>}
                {lookup?.existing_book_id && (
                  <Alert color="yellow">
                    {t('catalog.alreadyInCatalog')}{' '}
                    <Anchor
                      component={Link}
                      to={`/libraries/${libraryId}/catalog/${lookup.existing_book_id}`}
                    >
                      {t('catalog.openExisting')}
                    </Anchor>
                  </Alert>
                )}
                {lookup && !lookup.found && <Alert color="lilac">{lookup.detail}</Alert>}
                {lookup?.found && (
                  <Alert color="green">
                    {t('catalog.lookupFound', {
                      sources: [...new Set(Object.values(lookup.sources ?? {}))].join(', '),
                    })}
                  </Alert>
                )}
                {lookup && (lookup.unavailable?.length ?? 0) > 0 && (
                  <Alert color="yellow">
                    {t('catalog.lookupPartial', { services: lookup.unavailable?.join(', ') })}
                  </Alert>
                )}
              </Stack>
            </Card>
          )}

          <Card>
            <Grid gap="lg">
              <Grid.Col span={{ base: 12, sm: 3 }}>
                <Stack gap={6} align="center">
                  <BookCover src={coverSrc} title={form.values.title} width={160} />
                  {!book && (
                    <Text size="xs" c="dimmed" ta="center">
                      {t('catalog.coverHint')}
                    </Text>
                  )}
                </Stack>
              </Grid.Col>
              <Grid.Col span={{ base: 12, sm: 9 }}>
                <Stack gap="sm">
                  <Title order={4}>{t('catalog.bookData')}</Title>
                  <TextInput label={label('title', true)} {...form.getInputProps('title')} />
                  <TextInput label={label('subtitle')} {...form.getInputProps('subtitle')} />
                  <TextInput
                    label={label('authors')}
                    description={t('catalog.authorsHint')}
                    {...form.getInputProps('authors')}
                  />
                  <SimpleGrid cols={{ base: 1, xs: 2 }}>
                    <TextInput label={label('publisher')} {...form.getInputProps('publisher')} />
                    <TextInput
                      label={t('catalog.fields.edition')}
                      {...form.getInputProps('edition')}
                    />
                    <NumberInput
                      label={label('year')}
                      min={1400}
                      max={2100}
                      hideControls
                      {...form.getInputProps('year')}
                    />
                    <NumberInput
                      label={label('pages')}
                      min={1}
                      hideControls
                      {...form.getInputProps('pages')}
                    />
                    <TextInput label={label('language')} {...form.getInputProps('language')} />
                    {book && (
                      <TextInput
                        label={t('catalog.fields.isbn')}
                        {...form.getInputProps('isbn')}
                      />
                    )}
                  </SimpleGrid>
                  <Textarea
                    label={label('synopsis')}
                    rows={5}
                    resize="vertical"
                    {...form.getInputProps('synopsis')}
                  />
                </Stack>
              </Grid.Col>
            </Grid>
          </Card>

          <Card>
            <Stack gap="sm">
              <Title order={4}>{t('catalog.libraryData')}</Title>
              <SimpleGrid cols={{ base: 1, sm: 2 }}>
                <Select
                  label={t('catalog.fields.age_rating')}
                  withAsterisk
                  description={
                    lookup?.age_rating_hint ? t('catalog.matureHint') : t('catalog.ageHint')
                  }
                  data={AGE_RATINGS.map((r) => ({ value: r, label: t(`catalog.ageLong.${r}`) }))}
                  {...form.getInputProps('age_rating')}
                />
                <Stack gap={4}>
                  <MultiSelect
                    label={t('catalog.fields.genres')}
                    description={
                      lookup?.suggested_genre_ids?.length
                        ? t('catalog.genresSuggested')
                        : t('catalog.genresHint')
                    }
                    data={genreOptions}
                    searchable
                    clearable
                    {...form.getInputProps('genres')}
                  />
                  {canAddGenres && (
                    <Anchor component="button" type="button" size="sm" onClick={() => setGenreModal(true)}>
                      {t('catalog.newGenre')}
                    </Anchor>
                  )}
                </Stack>
                <TextInput
                  label={t('catalog.fields.shelf_location')}
                  placeholder={t('catalog.shelfPlaceholder')}
                  {...form.getInputProps('shelf_location')}
                />
                <TextInput
                  label={label('classification')}
                  description={t('catalog.classificationHint')}
                  {...form.getInputProps('classification')}
                />
                <NumberInput
                  label={t('catalog.fields.replacement_value')}
                  description={t('catalog.replacementHint')}
                  placeholder={t('catalog.replacementPlaceholder')}
                  {...MONEY_INPUT}
                  min={0}
                  {...form.getInputProps('replacement_value')}
                />
              </SimpleGrid>
            </Stack>
          </Card>

          <Card>
            <RuleProfilePicker
              libraryId={libraryId}
              kind="book"
              value={form.values.rule_profile}
              savedValue={book?.rule_profile == null ? '' : String(book.rule_profile)}
              impact={book?.local_only_impact}
              onChange={(value) => form.setFieldValue('rule_profile', value)}
            />
          </Card>

          {!book && (
            <Card>
              <Stack gap="sm">
                <Title order={4}>{t('catalog.copies')}</Title>
                <Group align="flex-start" wrap="wrap">
                  <NumberInput
                    label={t('catalog.fields.copyCount')}
                    min={0}
                    max={50}
                    w={130}
                    {...form.getInputProps('copies')}
                  />
                  <Select
                    label={t('catalog.fields.acquisition')}
                    w={170}
                    allowDeselect={false}
                    data={ACQUISITIONS.map((a) => ({
                      value: a,
                      label: t(`catalog.acquisition.${a}`),
                    }))}
                    {...form.getInputProps('acquisition')}
                  />
                  <DateField
                    label={t('catalog.fields.acquiredOn')}
                    w={180}
                    {...form.getInputProps('acquired_on')}
                  />
                </Group>
                <Text size="xs" c="dimmed">
                  {t('catalog.registrationHint')}
                </Text>
              </Stack>
            </Card>
          )}

          {formError && <Alert color="red">{formError}</Alert>}
          <Group justify="flex-end">
            <Button variant="default" component={Link} to={backTo}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={saving}>
              {t(book ? 'catalog.save' : 'catalog.create')}
            </Button>
          </Group>
        </Stack>
      </form>

      <NewGenreModal
        opened={genreModal}
        libraryId={libraryId}
        onClose={() => setGenreModal(false)}
        onCreated={(id) => {
          reloadGenres()
          form.setFieldValue('genres', [...form.values.genres, String(id)])
          setGenreModal(false)
        }}
      />
    </Stack>
  )
}
