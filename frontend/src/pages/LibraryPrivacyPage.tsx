import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Pagination,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Tabs,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import {
  privacyApi,
  type Dpo,
  type RequestFilter,
  type RequestStatus,
  type StaffDataRequestDetail,
} from '../api/privacy'
import { useAuth } from '../auth/useAuth'
import { DpoContact } from '../components/DpoContact'
import { useApiData } from '../hooks/useApiData'
import { formatPhone } from '../utils/br'
import { fullDate } from '../utils/dates'
import { deadline, statusColor } from '../utils/privacy'

const FILTERS: RequestFilter[] = ['open', 'due', 'closed', 'all']
const PAGE_SIZE = 50

/**
 * Owners and managers: members' data requests and the DPO (owners edit it). The privacy
 * policy itself is one of the legal documents owners publish.
 */
export function LibraryPrivacyPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<string | null>('requests')

  return (
    <Stack py="md">
      <div>
        <Title order={2}>{t('privacy.staff.title')}</Title>
        <Text c="dimmed" maw={760}>
          {t('privacy.staff.subtitle')}
        </Text>
      </div>
      <Tabs value={tab} onChange={setTab}>
        <Tabs.List>
          <Tabs.Tab value="requests">{t('privacy.staff.tabRequests')}</Tabs.Tab>
          <Tabs.Tab value="dpo">{t('privacy.staff.tabDpo')}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="requests" pt="md">
          <RequestsTab />
        </Tabs.Panel>
        <Tabs.Panel value="dpo" pt="md">
          <DpoTab />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  )
}

// --- Requests -------------------------------------------------------------------------------

function RequestsTab() {
  const { t, i18n } = useTranslation()
  const { refresh } = useAuth()
  const [filter, setFilter] = useState<RequestFilter>('open')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<number | null>(null)
  // Unsaved answer text in the open request: confirm before another one replaces it.
  const [dirty, setDirty] = useState(false)
  const detailRef = useRef<HTMLDivElement>(null)
  const phone = useMediaQuery('(max-width: 48em)')
  const key = `${filter}/${page}`
  const { data, error, reload } = useApiData(
    () => privacyApi.requests(filter, page).then((result) => ({ key, result })),
    key,
  )
  const list = data?.key === key ? data.result : null
  // The counts stay on screen while another filter or page loads.
  const counts = data?.result.counts

  function open(id: number) {
    if (id === selected) return
    if (dirty && !window.confirm(t('privacy.staff.discard'))) return
    setDirty(false)
    setSelected(id)
    // On phones the detail is under the list: bring it into view.
    requestAnimationFrame(() =>
      detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
    )
  }

  function choose(next: RequestFilter) {
    setFilter(next)
    setPage(1)
  }

  async function changed() {
    reload()
    await refresh() // the menu badge counts open requests
  }

  return (
    <Stack>
      <SegmentedControl
        value={filter}
        onChange={(value) => choose(value as RequestFilter)}
        data={FILTERS.map((value) => ({
          value,
          label: `${t(`privacy.filters.${value}`)}${counts ? ` · ${counts[value]}` : ''}`,
        }))}
        orientation={phone ? 'vertical' : 'horizontal'}
        fullWidth={phone}
        style={phone ? undefined : { alignSelf: 'flex-start' }}
      />
      <Text size="xs" c="dimmed">
        {t('privacy.filters.dueHint')}
      </Text>
      {error ? (
        <Alert color="red">{t('privacy.loadError')}</Alert>
      ) : !list ? (
        <Loader />
      ) : (
        <Grid gap="lg" align="flex-start">
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Card withBorder padding="xs" style={{ overflowX: 'auto' }}>
              {list.results.length === 0 ? (
                <Text c="dimmed" p="sm">
                  {t('privacy.staff.empty')}
                </Text>
              ) : (
                <Table highlightOnHover miw={460}>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>{t('privacy.staff.member')}</Table.Th>
                      <Table.Th>{t('privacy.staff.request')}</Table.Th>
                      <Table.Th>{t('privacy.staff.deadline')}</Table.Th>
                      <Table.Th>{t('privacy.staff.status')}</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {list.results.map((row) => {
                      const due = row.days_left === null ? null : deadline(row.days_left, t)
                      return (
                        <Table.Tr
                          key={row.id}
                          bg={selected === row.id ? 'var(--mantine-color-hub-light)' : undefined}
                        >
                          <Table.Td>
                            <Button
                              variant="subtle"
                              px={0}
                              h="auto"
                              onClick={() => open(row.id)}
                              aria-pressed={selected === row.id}
                            >
                              <Stack gap={0} align="flex-start">
                                <Text fw={700} size="sm">
                                  {row.member.name}
                                </Text>
                                {row.member.card && (
                                  <Text size="xs" c="dimmed">
                                    {row.member.card.replace(/(\d{4})(\d{4})/, '$1 $2')}
                                  </Text>
                                )}
                              </Stack>
                            </Button>
                          </Table.Td>
                          <Table.Td>
                            <Text size="sm">{row.kind_label}</Text>
                          </Table.Td>
                          <Table.Td style={{ whiteSpace: 'nowrap' }}>
                            {due ? (
                              <Badge
                                color={due.color}
                                variant="light"
                                styles={{
                                  root: { maxWidth: 'none' },
                                  label: { overflow: 'visible' },
                                }}
                              >
                                {due.label}
                              </Badge>
                            ) : (
                              <Text size="sm" c="dimmed">
                                —
                              </Text>
                            )}
                          </Table.Td>
                          <Table.Td>
                            <Text size="sm">
                              {row.closed_at
                                ? t('privacy.staff.closedOn', {
                                    status: row.status_label,
                                    date: fullDate(row.closed_at, i18n.language),
                                  })
                                : row.status_label}
                            </Text>
                          </Table.Td>
                        </Table.Tr>
                      )
                    })}
                  </Table.Tbody>
                </Table>
              )}
            </Card>
            {list.count > PAGE_SIZE && (
              <Pagination
                mt="sm"
                total={Math.ceil(list.count / PAGE_SIZE)}
                value={page}
                onChange={setPage}
              />
            )}
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 6 }} ref={detailRef}>
            {selected === null ? (
              <Text c="dimmed">{t('privacy.staff.pick')}</Text>
            ) : (
              <RequestDetail
                key={selected}
                requestId={selected}
                onChanged={changed}
                onDirtyChange={setDirty}
              />
            )}
          </Grid.Col>
        </Grid>
      )}
    </Stack>
  )
}

const NEXT: Record<RequestStatus, RequestStatus[]> = {
  received: ['in_review', 'answered', 'refused'],
  in_review: ['answered', 'refused'],
  answered: [],
  refused: [],
}

function RequestDetail({
  requestId,
  onChanged,
  onDirtyChange,
}: {
  requestId: number
  onChanged: () => Promise<void>
  onDirtyChange: (dirty: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const { data, error } = useApiData(() => privacyApi.request(requestId), '')
  const [request, setRequest] = useState<StaffDataRequestDetail | null>(null)
  const current = request ?? data
  const [status, setStatus] = useState<RequestStatus | null>(null)
  const [answer, setAnswer] = useState<string | null>(null)
  const [fieldError, setFieldError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'draft' | 'send' | null>(null)

  if (error) return <Alert color="red">{t('privacy.loadError')}</Alert>
  if (!current) return <Loader />

  const options = NEXT[current.status]
  // Answering is the usual next step; "Em análise" is offered while it is still received.
  const chosen = status ?? (options.includes('answered') ? 'answered' : null)
  const text = answer ?? current.draft_answer
  const due = current.days_left === null ? null : deadline(current.days_left, t)
  const needsText = chosen === 'answered' || chosen === 'refused'

  async function save(kind: 'draft' | 'send') {
    if (!current) return
    if (kind === 'send' && needsText && !text.trim()) {
      setFieldError(
        t(chosen === 'refused' ? 'privacy.staff.reasonRequired' : 'privacy.staff.answerRequired'),
      )
      return
    }
    setFieldError(null)
    setBusy(kind)
    try {
      let updated: StaffDataRequestDetail
      if (kind === 'draft') {
        updated = await privacyApi.saveDraft(current.id, text)
      } else {
        // Moving to review keeps what was typed as the draft.
        if (!needsText && text !== current.draft_answer) {
          await privacyApi.saveDraft(current.id, text)
        }
        updated = await privacyApi.changeStatus(current.id,
          chosen!,
          needsText ? text : '',
        )
      }
      setRequest(updated)
      setStatus(null)
      setAnswer(null)
      onDirtyChange(false)
      notifications.show({
        color: 'green',
        message: t(kind === 'draft' ? 'privacy.staff.draftSaved' : 'privacy.staff.sent'),
      })
      if (kind === 'send') await onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors.answer) setFieldError(err.fieldErrors.answer)
      else
        notifications.show({
          color: 'red',
          message: err instanceof ApiError ? err.message : t('errors.unexpected'),
        })
    } finally {
      setBusy(null)
    }
  }

  return (
    <Card withBorder>
      <Stack gap="sm">
        <Group justify="space-between" align="flex-start" gap="xs">
          <div>
            <Title order={3}>{current.kind_label}</Title>
            <Text size="sm" c="dimmed">
              {t('privacy.staff.meta', {
                name: current.member.name,
                created: fullDate(current.created_at, i18n.language),
                due: fullDate(current.due_on, i18n.language),
              })}
            </Text>
          </div>
          {due ? (
            <Badge color={due.color} size="lg" variant="light">
              {due.label}
            </Badge>
          ) : (
            <Badge color={statusColor(current.status)} size="lg" variant="light">
              {current.status_label}
            </Badge>
          )}
        </Group>
        <Card bg="var(--mantine-color-hub-light)" padding="sm">
          <Text size="xs" fw={800} c="dimmed">
            {t('privacy.staff.memberWrote')}
          </Text>
          <Text size="sm" style={{ whiteSpace: 'pre-line' }}>
            {current.description || t('privacy.staff.noDescription')}
          </Text>
        </Card>
        <Stack gap={2} component="ol" m={0} pl="md">
          {current.updates.map((u, index) => (
            <Text component="li" size="sm" c="dimmed" key={index}>
              {t('privacy.staff.update', {
                date: fullDate(u.created_at, i18n.language),
                status: u.status_label,
                by: u.by ?? t('audit.system'),
              })}
            </Text>
          ))}
        </Stack>
        {options.length > 0 && current.member.id === user?.id ? (
          <Alert color="yellow">{t('privacy.staff.ownRequest')}</Alert>
        ) : options.length === 0 ? (
          <Alert
            color={current.status === 'refused' ? 'red' : 'green'}
            title={t(
              current.status === 'refused'
                ? 'privacy.staff.reasonSent'
                : 'privacy.staff.answerSent',
              { by: current.closed_by ?? '' },
            )}
          >
            <Text size="sm" style={{ whiteSpace: 'pre-line' }}>
              {current.answer}
            </Text>
          </Alert>
        ) : (
          <>
            <Select
              label={t('privacy.staff.newStatus')}
              data={options.map((value) => ({ value, label: t(`privacy.status.${value}`) }))}
              value={chosen}
              onChange={(value) => setStatus(value as RequestStatus)}
              allowDeselect={false}
              maw={280}
            />
            <Textarea
              label={t(
                chosen === 'refused' ? 'privacy.staff.reasonLabel' : 'privacy.staff.answerLabel',
              )}
              description={chosen === 'in_review' ? t('privacy.staff.reviewHint') : undefined}
              autosize
              minRows={5}
              maxLength={5000}
              value={text}
              onChange={(e) => {
                setAnswer(e.currentTarget.value)
                onDirtyChange(true)
              }}
              error={fieldError}
            />
            <Text size="xs" c="dimmed">
              {t('privacy.staff.answerNote')}
            </Text>
            <Group justify="flex-end">
              <Button
                variant="default"
                loading={busy === 'draft'}
                disabled={busy !== null}
                onClick={() => void save('draft')}
              >
                {t('privacy.staff.saveDraft')}
              </Button>
              <Button
                color={chosen === 'refused' ? 'red' : undefined}
                loading={busy === 'send'}
                disabled={busy !== null}
                onClick={() => void save('send')}
              >
                {t(`privacy.staff.send_${chosen}`)}
              </Button>
            </Group>
          </>
        )}
      </Stack>
    </Card>
  )
}

// --- DPO ------------------------------------------------------------------------------------

function DpoTab() {
  const { t, i18n } = useTranslation()
  const { data, error } = useApiData(() => privacyApi.dpo(), 'dpo')
  if (error) return <Alert color="red">{t('privacy.loadError')}</Alert>
  if (!data) return <Loader />
  const formatted = (n: number) => new Intl.NumberFormat(i18n.language).format(n)
  return (
    <Stack>
      {data.can_edit ? <DpoForm initial={data.dpo} /> : <DpoView dpo={data.dpo} />}
      <Card withBorder>
        <Stack gap="xs">
          <Title order={3}>{t('privacy.staff.policyTitle')}</Title>
          {data.policy_version === null ? (
            <Text size="sm">{t('privacy.staff.noPolicy')}</Text>
          ) : (
            <Text size="sm">
              {t('privacy.staff.policyAccepted', {
                version: data.policy_version,
                accepted: formatted(data.accepted_by),
                members: formatted(data.members),
              })}
            </Text>
          )}
          <Text size="sm" c="dimmed">
            {t(data.can_edit ? 'privacy.staff.policyOwner' : 'privacy.staff.policyManager')}
          </Text>
        </Stack>
      </Card>
    </Stack>
  )
}

/** Managers see the DPO; only owners change it. */
function DpoView({ dpo }: { dpo: Dpo | null }) {
  const { t } = useTranslation()
  return (
    <Card withBorder>
      <Stack gap="xs">
        <Title order={3}>{t('privacy.dpo.title')}</Title>
        {dpo ? (
          <DpoContact dpo={dpo} />
        ) : (
          <Alert color="yellow">{t('privacy.dpo.missing')}</Alert>
        )}
        <Text size="sm" c="dimmed">
          {t('privacy.dpo.ownerOnly')}
        </Text>
      </Stack>
    </Card>
  )
}

function DpoForm({ initial }: { initial: Dpo | null }) {
  const { t } = useTranslation()
  const [values, setValues] = useState<Dpo>(
    initial
      ? { ...initial, phone: initial.phone ? formatPhone(initial.phone) : '' }
      : { name: '', email: '', phone: '' },
  )
  const [saved, setSaved] = useState(initial !== null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const set = (field: keyof Dpo) => (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.currentTarget.value // read now: the event is gone when the updater runs
    setValues((v) => ({ ...v, [field]: value }))
  }

  async function save() {
    const found: Record<string, string> = {}
    if (!values.name.trim()) found.name = t('validation.required')
    if (!values.email.trim()) found.email = t('validation.required')
    setErrors(found)
    if (Object.keys(found).length > 0) return
    setBusy(true)
    try {
      const result = await privacyApi.saveDpo(values)
      setValues({ ...result, phone: result.phone ? formatPhone(result.phone) : '' })
      setSaved(true)
      notifications.show({ color: 'green', message: t('privacy.dpo.saved') })
    } catch (err) {
      if (err instanceof ApiError) setErrors(err.fieldErrors)
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card withBorder>
      <Stack>
        <Title order={3}>{t('privacy.dpo.title')}</Title>
        <Text size="sm" c="dimmed" maw={680}>
          {t('privacy.dpo.hint')}
        </Text>
        {!saved && <Alert color="yellow">{t('privacy.dpo.missing')}</Alert>}
        <Grid>
          <Grid.Col span={{ base: 12, sm: 4 }}>
            <TextInput
              label={t('privacy.dpo.name')}
              required
              maxLength={150}
              value={values.name}
              onChange={set('name')}
              error={errors.name}
            />
          </Grid.Col>
          <Grid.Col span={{ base: 12, sm: 4 }}>
            <TextInput
              label={t('fields.email')}
              type="email"
              required
              value={values.email}
              onChange={set('email')}
              error={errors.email}
            />
          </Grid.Col>
          <Grid.Col span={{ base: 12, sm: 4 }}>
            <TextInput
              label={t('privacy.dpo.phone')}
              value={values.phone}
              onChange={set('phone')}
              error={errors.phone}
            />
          </Grid.Col>
        </Grid>
        <Group justify="flex-end">
          <Button loading={busy} onClick={() => void save()}>
            {t('common.save')}
          </Button>
        </Group>
      </Stack>
    </Card>
  )
}
