import {
  Alert,
  Anchor,
  Badge,
  Box,
  Button,
  Card,
  Collapse,
  Grid,
  Group,
  Loader,
  Modal,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ApiError } from '../api/client'
import {
  ACQUISITIONS,
  magazinesApi,
  type Acquisition,
  type Issue,
  type Magazine,
} from '../api/catalog'
import { loansApi, type LoanRule } from '../api/loans'
import { useAuth } from '../auth/useAuth'
import { AgeRatingBadge } from '../components/AgeRatingBadge'
import { BookCover } from '../components/BookCover'
import { BorrowPanel } from '../components/BorrowPanel'
import { CopiesSection } from '../components/CopiesSection'
import { CoverActions } from '../components/CoverActions'
import { DateField } from '../components/DateField'
import { QueueButton } from '../components/QueueButton'
import { ArrowLeftIcon, LockIcon, PlusIcon } from '../components/icons'
import { useApiData } from '../hooks/useApiData'
import { currentYear, issueDate, issueLabel, monthOptions } from '../utils/issues'
import { brl } from '../utils/money'

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback
}

export function MagazineDetailPage() {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const params = useParams()
  const libraryId = Number(params.libraryId)
  const magazineId = Number(params.magazineId)
  const { data: magazine, error, reload } = useApiData(
    () => magazinesApi.get(libraryId, magazineId),
    `${libraryId}/${magazineId}`,
  )
  const isStaff = user?.staff_roles.some((s) => s.library_id === libraryId) ?? false
  const [issueModal, setIssueModal] = useState<Issue | 'new' | null>(null)

  if (error) return <Alert color="red">{t('magazines.notFound')}</Alert>
  if (!magazine) return <Loader />

  const details: [string, string][] = [
    ['catalog.fields.publisher', magazine.publisher],
    ['magazines.fields.issn', magazine.issn],
    ['catalog.fields.language', magazine.language],
    ['catalog.fields.classification', magazine.classification],
    ['catalog.fields.shelf_location', magazine.shelf_location],
    [
      'catalog.fields.replacement_value',
      magazine.replacement_value === null
        ? t('catalog.libraryDefault', { value: brl(magazine.default_replacement_value) })
        : brl(magazine.replacement_value),
    ],
  ]

  return (
    <Stack py="md">
      <Anchor component={Link} to={`/libraries/${libraryId}/catalog?type=magazines`} size="sm">
        <Group gap={4}>
          <ArrowLeftIcon size={16} />
          {t('magazines.back')}
        </Group>
      </Anchor>

      <Grid gap="xl">
        <Grid.Col span={{ base: 12, xs: 4, md: 3 }}>
          <BookCover src={magazine.cover_url} title={magazine.title} />
        </Grid.Col>
        <Grid.Col span={{ base: 12, xs: 8, md: 9 }}>
          <Stack gap="sm">
            <div>
              <Group gap="xs">
                <Badge variant="light" color="hub">
                  {t('magazines.badge')}
                </Badge>
              </Group>
              <Title order={2} mt={4}>
                {magazine.title}
              </Title>
              <Text c="dimmed">{t('magazines.issuesCount', { count: magazine.issues_count })}</Text>
            </div>
            <Group gap="xs">
              <AgeRatingBadge rating={magazine.age_rating} size="md" />
              {magazine.genres.map((g) => (
                <Badge key={g.id} variant="light" color="lilac">
                  {g.name}
                </Badge>
              ))}
              {!magazine.is_active && <Badge color="gray">{t('catalog.inactive')}</Badge>}
            </Group>
            {magazine.age_restricted && (
              <Alert color="red" icon={<LockIcon />}>
                {t('magazines.ageRestrictedLong', { age: magazine.age_rating })}
              </Alert>
            )}
            <Card>
              <Table variant="vertical" withRowBorders={false} layout="fixed">
                <Table.Tbody>
                  {details
                    .filter(([, value]) => value)
                    .map(([key, value]) => (
                      <Table.Tr key={key}>
                        <Table.Th w={190}>{t(key)}</Table.Th>
                        <Table.Td>{value}</Table.Td>
                      </Table.Tr>
                    ))}
                </Table.Tbody>
              </Table>
            </Card>
            {magazine.description && (
              <Text style={{ whiteSpace: 'pre-line' }}>{magazine.description}</Text>
            )}
            {isStaff && (
              <StaffMagazineActions magazine={magazine} libraryId={libraryId} onChange={reload} />
            )}
          </Stack>
        </Grid.Col>
      </Grid>

      <Group justify="space-between" mt="md">
        <Title order={3}>{t('magazines.issues')}</Title>
        {isStaff && (
          <Button leftSection={<PlusIcon />} onClick={() => setIssueModal('new')}>
            {t('magazines.addIssue')}
          </Button>
        )}
      </Group>

      {magazine.issues.length === 0 ? (
        <Text c="dimmed">{t('magazines.noIssues')}</Text>
      ) : (
        <Stack>
          {magazine.issues.map((issue) => (
            <IssueCard
              key={issue.id}
              issue={issue}
              libraryId={libraryId}
              isStaff={isStaff}
              restricted={magazine.age_restricted}
              magazineActive={magazine.is_active}
              loanRule={magazine.loan_rule}
              language={i18n.resolvedLanguage ?? 'pt-BR'}
              onEdit={() => setIssueModal(issue)}
              onChange={reload}
            />
          ))}
        </Stack>
      )}

      {issueModal !== null && (
        <IssueModal
          libraryId={libraryId}
          magazineId={magazine.id}
          issue={issueModal === 'new' ? null : issueModal}
          onClose={() => setIssueModal(null)}
          onSaved={() => {
            setIssueModal(null)
            reload()
          }}
        />
      )}
    </Stack>
  )
}

function StaffMagazineActions({
  magazine,
  libraryId,
  onChange,
}: {
  magazine: Magazine
  libraryId: number
  onChange: () => void
}) {
  const { t } = useTranslation()
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)

  async function toggleActive() {
    setBusy(true)
    try {
      await magazinesApi.update(libraryId, magazine.id, { is_active: !magazine.is_active })
      notifications.show({
        color: 'green',
        message: t(magazine.is_active ? 'magazines.deactivated' : 'magazines.reactivated'),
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
      <Button component={Link} to={`/library/${libraryId}/magazines/${magazine.id}/edit`}>
        {t('catalog.edit')}
      </Button>
      {magazine.is_active ? (
        <Button variant="light" color="red" onClick={() => setConfirming(true)}>
          {t('magazines.deactivate')}
        </Button>
      ) : (
        <Button variant="light" color="green" loading={busy} onClick={() => void toggleActive()}>
          {t('magazines.reactivate')}
        </Button>
      )}
      <Modal
        opened={confirming}
        onClose={() => setConfirming(false)}
        title={t('magazines.deactivate')}
      >
        <Stack>
          <Text>{t('magazines.deactivateConfirm', { title: magazine.title })}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </Button>
            <Button color="red" loading={busy} onClick={() => void toggleActive()}>
              {t('magazines.deactivate')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Group>
  )
}

function IssueCard({
  issue,
  libraryId,
  isStaff,
  restricted,
  magazineActive,
  loanRule,
  language,
  onEdit,
  onChange,
}: {
  issue: Issue
  libraryId: number
  isStaff: boolean
  restricted: boolean
  magazineActive: boolean
  loanRule: LoanRule
  language: string
  onEdit: () => void
  onChange: () => void
}) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)

  async function toggleActive() {
    setBusy(true)
    try {
      await magazinesApi.updateIssue(libraryId, issue.id, { is_active: !issue.is_active })
      onChange()
    } catch (err) {
      notifications.show({ color: 'red', message: errorMessage(err, t('errors.unexpected')) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card style={{ opacity: issue.is_active ? 1 : 0.6 }}>
      <Group align="flex-start" wrap="nowrap" gap="md">
        <Box w={72} style={{ flexShrink: 0 }}>
          <BookCover src={issue.cover_url} title={issue.number} />
        </Box>
        <Stack gap={4} style={{ flex: 1, minWidth: 0 }}>
          <Group gap="xs">
            <Text fw={800}>{issueLabel(issue.number, t)}</Text>
            <Text c="dimmed" size="sm">
              {issueDate(issue, language)}
            </Text>
            {!issue.is_active && (
              <Badge color="gray" size="sm">
                {t('catalog.inactive')}
              </Badge>
            )}
          </Group>
          {issue.headline && <Text>{issue.headline}</Text>}
          {!restricted && (
            <Text size="sm" fw={700} c={issue.copies_available > 0 ? 'green' : 'dimmed'}>
              {issue.copies_available > 0
                ? t('catalog.available', {
                    available: issue.copies_available,
                    total: issue.copies_total,
                  })
                : t('catalog.unavailable')}
            </Text>
          )}
          <BorrowPanel
            libraryId={libraryId}
            request={() => loansApi.requestIssue(libraryId, issue.id)}
            myLoan={issue.my_loan}
            reserve={() => loansApi.reserveIssue(libraryId, issue.id)}
            myReservation={issue.my_reservation}
            available={issue.copies_available}
            restricted={restricted}
            active={issue.is_active && magazineActive}
            rule={loanRule}
            onChange={onChange}
            compact
          />
          {isStaff && (
            <QueueButton
              libraryId={libraryId}
              kind="issue"
              itemId={issue.id}
              length={issue.queue_length ?? 0}
              onChange={onChange}
            />
          )}
          {isStaff && issue.notes && (
            <Text size="sm" c="dimmed">
              {issue.notes}
            </Text>
          )}
        </Stack>
        {isStaff && (
          <Button
            variant="light"
            size="xs"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
          >
            {t(open ? 'magazines.closeManage' : 'magazines.manage')}
          </Button>
        )}
      </Group>
      {isStaff && (
        <Collapse expanded={open}>
          <Grid gap="lg" mt="md">
            <Grid.Col span={{ base: 12, sm: 3 }}>
              <Stack gap="xs">
                <CoverActions
                  hasCover={Boolean(issue.cover_url)}
                  upload={(file) => magazinesApi.uploadIssueCover(libraryId, issue.id, file)}
                  remove={() => magazinesApi.removeIssueCover(libraryId, issue.id)}
                  onChange={onChange}
                />
                <Button variant="default" size="xs" onClick={onEdit}>
                  {t('magazines.editIssue')}
                </Button>
                <Button
                  variant="subtle"
                  size="xs"
                  color={issue.is_active ? 'red' : 'green'}
                  loading={busy}
                  onClick={() => void toggleActive()}
                >
                  {t(issue.is_active ? 'magazines.deactivateIssue' : 'magazines.reactivateIssue')}
                </Button>
              </Stack>
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 9 }}>
              {open && (
                <CopiesSection
                  cacheKey={`issue-${issue.id}`}
                  load={() => magazinesApi.issueCopies(libraryId, issue.id)}
                  add={(data) => magazinesApi.addIssueCopies(libraryId, issue.id, data)}
                  libraryId={libraryId}
                  onChange={onChange}
                />
              )}
            </Grid.Col>
          </Grid>
        </Collapse>
      )}
    </Card>
  )
}

interface IssueValues {
  number: string
  month: string | null
  year: number | string
  headline: string
  notes: string
  copies: number | string
  acquisition: Acquisition
  acquired_on: string
}

function IssueModal({
  libraryId,
  magazineId,
  issue,
  onClose,
  onSaved,
}: {
  libraryId: number
  magazineId: number
  issue: Issue | null
  onClose: () => void
  onSaved: () => void
}) {
  const { t, i18n } = useTranslation()
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const form = useForm<IssueValues>({
    initialValues: {
      number: issue?.number ?? '',
      month: issue?.month ? String(issue.month) : null,
      year: issue?.year ?? currentYear(),
      headline: issue?.headline ?? '',
      notes: issue?.notes ?? '',
      copies: 1,
      acquisition: 'purchase',
      acquired_on: '',
    },
    validate: {
      number: (value) => (value.trim() ? null : t('validation.required')),
      year: (value) => (value === '' ? t('validation.required') : null),
    },
  })
  const months = monthOptions(language)

  async function submit(values: IssueValues) {
    setSaving(true)
    setFormError(null)
    const data = {
      number: values.number.trim(),
      year: Number(values.year),
      month: values.month ? Number(values.month) : null,
      headline: values.headline.trim(),
      notes: values.notes.trim(),
    }
    try {
      if (issue) {
        await magazinesApi.updateIssue(libraryId, issue.id, data)
      } else {
        await magazinesApi.createIssue(libraryId, magazineId, {
          ...data,
          copies: Number(values.copies) || 0,
          acquisition: values.acquisition,
          acquired_on: values.acquired_on || null,
        })
      }
      notifications.show({
        color: 'green',
        message: t(issue ? 'magazines.issueSaved' : 'magazines.issueCreated', {
          label: issueLabel(data.number, t),
        }),
      })
      onSaved()
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
      } else {
        setFormError(errorMessage(err, t('errors.unexpected')))
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t(issue ? 'magazines.editIssue' : 'magazines.addIssue')}
      size="lg"
    >
      <form onSubmit={form.onSubmit((values) => void submit(values))} noValidate>
        <Stack>
          <SimpleGrid cols={{ base: 1, xs: 3 }}>
            <TextInput
              label={t('magazines.fields.number')}
              placeholder="482"
              withAsterisk
              {...form.getInputProps('number')}
            />
            <Select
              label={t('magazines.fields.month')}
              placeholder={t('magazines.noMonth')}
              data={months}
              clearable
              {...form.getInputProps('month')}
            />
            <NumberInput
              label={t('catalog.fields.year')}
              withAsterisk
              min={1800}
              max={2100}
              hideControls
              {...form.getInputProps('year')}
            />
          </SimpleGrid>
          <TextInput
            label={t('magazines.fields.headline')}
            placeholder={t('magazines.headlinePlaceholder')}
            {...form.getInputProps('headline')}
          />
          <TextInput label={t('catalog.fields.notes')} {...form.getInputProps('notes')} />
          {!issue && (
            <>
              <Group align="flex-start" wrap="wrap">
                <NumberInput
                  label={t('catalog.fields.copyCount')}
                  min={0}
                  max={50}
                  w={120}
                  {...form.getInputProps('copies')}
                />
                <Select
                  label={t('catalog.fields.acquisition')}
                  w={160}
                  allowDeselect={false}
                  data={ACQUISITIONS.map((a) => ({
                    value: a,
                    label: t(`catalog.acquisition.${a}`),
                  }))}
                  {...form.getInputProps('acquisition')}
                />
                <DateField
                  label={t('catalog.fields.acquiredOn')}
                  w={170}
                  {...form.getInputProps('acquired_on')}
                />
              </Group>
              <Text size="xs" c="dimmed">
                {t('magazines.issueCoverHint')}
              </Text>
            </>
          )}
          {formError && <Alert color="red">{formError}</Alert>}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={saving}>
              {t(issue ? 'catalog.save' : 'magazines.createIssue')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
