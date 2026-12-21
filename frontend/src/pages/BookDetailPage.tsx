import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Modal,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ApiError } from '../api/client'
import {
  catalogApi,
  type Book,
} from '../api/catalog'
import { loansApi } from '../api/loans'
import { useAuth } from '../auth/useAuth'
import { AgeRatingBadge } from '../components/AgeRatingBadge'
import { BookCover } from '../components/BookCover'
import { BorrowPanel } from '../components/BorrowPanel'
import { CopiesSection } from '../components/CopiesSection'
import { CoverActions } from '../components/CoverActions'
import { QueueButton } from '../components/QueueButton'
import { ArrowLeftIcon, LockIcon } from '../components/icons'
import { useApiData } from '../hooks/useApiData'
import { memberRule } from '../utils/loanRules'
import { brl } from '../utils/money'

export function BookDetailPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const params = useParams()
  const libraryId = Number(params.libraryId)
  const bookId = Number(params.bookId)
  const { data: book, error, reload } = useApiData(
    () => catalogApi.book(libraryId, bookId),
    `${libraryId}/${bookId}`,
  )
  const isStaff = user?.staff_roles.some((s) => s.library_id === libraryId) ?? false

  if (error) return <Alert color="red">{t('catalog.notFound')}</Alert>
  if (!book) return <Loader />

  const details: [string, string | number | null][] = [
    ['catalog.fields.publisher', book.publisher],
    ['catalog.fields.year', book.year],
    ['catalog.fields.edition', book.edition],
    ['catalog.fields.pages', book.pages],
    ['catalog.fields.language', book.language],
    ['catalog.fields.isbn', book.isbn],
    ['catalog.fields.classification', book.classification],
    ['catalog.fields.shelf_location', book.shelf_location],
    [
      'catalog.fields.replacement_value',
      book.replacement_value === null
        ? t('catalog.libraryDefault', { value: brl(book.default_replacement_value) })
        : brl(book.replacement_value),
    ],
    // Which rule applies: what differs from the library's general rule, or the general rule.
    [
      'rules.bookRule',
      book.loan_rule?.local_only
        ? t('rules.readHere')
        : memberRule(book.loan_rule, t) || t('rules.general'),
    ],
  ]

  return (
    <Stack py="md">
      <Anchor component={Link} to={`/libraries/${libraryId}/catalog`} size="sm">
        <Group gap={4}>
          <ArrowLeftIcon size={16} />
          {t('catalog.back')}
        </Group>
      </Anchor>

      <Grid gap="xl">
        <Grid.Col span={{ base: 12, xs: 4, md: 3 }}>
          <Stack>
            <BookCover src={book.cover_url} title={book.title} />
            {isStaff && (
              <CoverActions
                hasCover={Boolean(book.cover_url)}
                upload={(file) => catalogApi.uploadCover(libraryId, book.id, file)}
                remove={() => catalogApi.removeCover(libraryId, book.id)}
                onChange={reload}
              />
            )}
          </Stack>
        </Grid.Col>
        <Grid.Col span={{ base: 12, xs: 8, md: 9 }}>
          <Stack gap="sm">
            <div>
              <Title order={2}>{book.title}</Title>
              {book.subtitle && (
                <Text size="lg" c="dimmed">
                  {book.subtitle}
                </Text>
              )}
              {book.authors && <Text fw={600}>{book.authors.replaceAll(';', ',')}</Text>}
            </div>
            <Group gap="xs">
              <AgeRatingBadge rating={book.age_rating} size="md" />
              {book.genres.map((g) => (
                <Badge key={g.id} variant="light" color="lilac">
                  {g.name}
                </Badge>
              ))}
              {!book.is_active && <Badge color="gray">{t('catalog.inactive')}</Badge>}
            </Group>

            {book.age_restricted ? (
              <Alert color="red" icon={<LockIcon />}>
                {t('catalog.ageRestrictedLong', { age: book.age_rating })}
              </Alert>
            ) : (
              <Text fw={700} c={book.copies_available > 0 ? 'green' : 'dimmed'}>
                {book.copies_available > 0
                  ? t('catalog.available', {
                      available: book.copies_available,
                      total: book.copies_total,
                    })
                  : t('catalog.unavailable')}
              </Text>
            )}
            <BorrowPanel
              libraryId={libraryId}
              request={() => loansApi.requestBook(libraryId, book.id)}
              myLoan={book.my_loan}
              reserve={() => loansApi.reserveBook(libraryId, book.id)}
              myReservation={book.my_reservation}
              available={book.copies_available}
              restricted={book.age_restricted}
              active={book.is_active}
              rule={book.loan_rule}
              onChange={reload}
            />
            {isStaff && (
              <QueueButton
                libraryId={libraryId}
                kind="book"
                itemId={book.id}
                length={book.queue_length ?? 0}
                onChange={reload}
              />
            )}

            <Card>
              <Table variant="vertical" withRowBorders={false} layout="fixed">
                <Table.Tbody>
                  {details
                    .filter(([, value]) => value !== null && value !== '')
                    .map(([key, value]) => (
                      <Table.Tr key={key}>
                        <Table.Th w={190}>{t(key)}</Table.Th>
                        <Table.Td>{value}</Table.Td>
                      </Table.Tr>
                    ))}
                </Table.Tbody>
              </Table>
            </Card>

            {book.synopsis && (
              <div>
                <Title order={4} mb={4}>
                  {t('catalog.fields.synopsis')}
                </Title>
                <Text style={{ whiteSpace: 'pre-line' }}>{book.synopsis}</Text>
              </div>
            )}

            {isStaff && <StaffBookActions book={book} libraryId={libraryId} onChange={reload} />}
          </Stack>
        </Grid.Col>
      </Grid>

      {isStaff && (
        <Card>
          <CopiesSection
            cacheKey={`book-${book.id}`}
            load={() => catalogApi.copies(libraryId, book.id)}
            add={(data) => catalogApi.addCopies(libraryId, book.id, data)}
            libraryId={libraryId}
            onChange={reload}
          />
        </Card>
      )}
    </Stack>
  )
}

interface SectionProps {
  book: Book
  libraryId: number
  onChange: () => void
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback
}

function StaffBookActions({ book, libraryId, onChange }: SectionProps) {
  const { t } = useTranslation()
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)

  async function toggleActive() {
    setBusy(true)
    try {
      await catalogApi.updateBook(libraryId, book.id, { is_active: !book.is_active })
      notifications.show({
        color: 'green',
        message: t(book.is_active ? 'catalog.deactivated' : 'catalog.reactivated'),
      })
      onChange()
    } catch (err) {
      notifications.show({ color: 'red', message: errorMessage(err, t('errors.unexpected')) })
    } finally {
      setBusy(false)
      setConfirming(false)
    }
  }

  return (
    <Group mt="sm">
      <Button component={Link} to={`/library/${libraryId}/catalog/${book.id}/edit`}>
        {t('catalog.edit')}
      </Button>
      {book.is_active ? (
        <Button variant="light" color="red" onClick={() => setConfirming(true)}>
          {t('catalog.deactivate')}
        </Button>
      ) : (
        <Button variant="light" color="green" loading={busy} onClick={() => void toggleActive()}>
          {t('catalog.reactivate')}
        </Button>
      )}
      <Modal opened={confirming} onClose={() => setConfirming(false)} title={t('catalog.deactivate')}>
        <Stack>
          <Text>{t('catalog.deactivateConfirm', { title: book.title })}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </Button>
            <Button color="red" loading={busy} onClick={() => void toggleActive()}>
              {t('catalog.deactivate')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Group>
  )
}
