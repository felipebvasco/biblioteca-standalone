import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Modal,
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
import { useParams } from 'react-router'

import { ApiError } from '../api/client'
import {
  privacyApi,
  type Dpo,
  type PolicyInput,
  type PolicyPanel,
  type RequestFilter,
  type RequestStatus,
  type StaffDataRequestDetail,
} from '../api/privacy'
import { useAuth } from '../auth/useAuth'
import { Markdown } from '../components/Markdown'
import { useApiData } from '../hooks/useApiData'
import { formatPhone } from '../utils/br'
import { fullDate } from '../utils/dates'
import { deadline, statusColor } from '../utils/privacy'

const FILTERS: RequestFilter[] = ['open', 'due', 'closed', 'all']
const PAGE_SIZE = 50

/** Owners and managers: members' data requests, the library's privacy policy and its DPO. */
export function LibraryPrivacyPage() {
  const { t } = useTranslation()
  const libraryId = Number(useParams().libraryId)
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
          <Tabs.Tab value="policy">{t('privacy.staff.tabPolicy')}</Tabs.Tab>
          <Tabs.Tab value="dpo">{t('privacy.staff.tabDpo')}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="requests" pt="md">
          <RequestsTab libraryId={libraryId} />
        </Tabs.Panel>
        <Tabs.Panel value="policy" pt="md">
          <PolicyTab libraryId={libraryId} />
        </Tabs.Panel>
        <Tabs.Panel value="dpo" pt="md">
          <DpoTab libraryId={libraryId} />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  )
}

// --- Requests -------------------------------------------------------------------------------

function RequestsTab({ libraryId }: { libraryId: number }) {
  const { t, i18n } = useTranslation()
  const { refresh } = useAuth()
  const [filter, setFilter] = useState<RequestFilter>('open')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<number | null>(null)
  // Unsaved answer text in the open request: confirm before another one replaces it.
  const [dirty, setDirty] = useState(false)
  const detailRef = useRef<HTMLDivElement>(null)
  const phone = useMediaQuery('(max-width: 48em)')
  const key = `${libraryId}/${filter}/${page}`
  const { data, error, reload } = useApiData(
    () => privacyApi.requests(libraryId, filter, page).then((result) => ({ key, result })),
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
                libraryId={libraryId}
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
  libraryId,
  requestId,
  onChanged,
  onDirtyChange,
}: {
  libraryId: number
  requestId: number
  onChanged: () => Promise<void>
  onDirtyChange: (dirty: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const { user } = useAuth()
  const { data, error } = useApiData(() => privacyApi.request(libraryId, requestId), '')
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
        updated = await privacyApi.saveDraft(libraryId, current.id, text)
      } else {
        // Moving to review keeps what was typed as the draft.
        if (!needsText && text !== current.draft_answer) {
          await privacyApi.saveDraft(libraryId, current.id, text)
        }
        updated = await privacyApi.changeStatus(
          libraryId,
          current.id,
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

// --- Policy ---------------------------------------------------------------------------------

const EMPTY_POLICY: PolicyInput = { content_pt: '', content_en: '', changes_pt: '', changes_en: '' }

function PolicyTab({ libraryId }: { libraryId: number }) {
  const { t } = useTranslation()
  const { data, error, reload } = useApiData(() => privacyApi.policy(libraryId), `${libraryId}`)
  if (error) return <Alert color="red">{t('privacy.loadError')}</Alert>
  if (!data) return <Loader />
  return (
    <PolicyEditor
      key={data.current?.version ?? 0}
      libraryId={libraryId}
      panel={data}
      onPublished={reload}
    />
  )
}

function PolicyEditor({
  libraryId,
  panel,
  onPublished,
}: {
  libraryId: number
  panel: PolicyPanel
  onPublished: () => void
}) {
  const { t, i18n } = useTranslation()
  const current = panel.current
  const [values, setValues] = useState<PolicyInput>(
    current
      ? {
          content_pt: current.content_pt,
          content_en: current.content_en,
          changes_pt: '',
          changes_en: '',
        }
      : EMPTY_POLICY,
  )
  const [language, setLanguage] = useState<'pt' | 'en'>('pt')
  const [preview, setPreview] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [reading, setReading] = useState<number | null>(null)
  const nextVersion = (current?.version ?? 0) + 1
  const set = (field: keyof PolicyInput) => (value: string) =>
    setValues((v) => ({ ...v, [field]: value }))

  function validate(): boolean {
    const found: Record<string, string> = {}
    const required: (keyof PolicyInput)[] = current
      ? ['content_pt', 'content_en', 'changes_pt', 'changes_en']
      : ['content_pt', 'content_en']
    for (const field of required) if (!values[field].trim()) found[field] = t('validation.required')
    showErrors(found)
    return Object.keys(found).length === 0
  }

  /** Shows the errors and switches to the language of the first one. */
  function showErrors(found: Record<string, string>) {
    setErrors(found)
    if (found.content_pt || found.changes_pt) setLanguage('pt')
    else if (found.content_en || found.changes_en) setLanguage('en')
  }

  async function publish() {
    setBusy(true)
    try {
      await privacyApi.publish(libraryId, values)
      notifications.show({
        color: 'green',
        message: t('privacy.policy.published', { version: nextVersion }),
      })
      setConfirming(false)
      onPublished()
    } catch (err) {
      setConfirming(false)
      if (err instanceof ApiError) showErrors(err.fieldErrors)
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
    }
  }

  const content = language === 'pt' ? 'content_pt' : 'content_en'
  const changes = language === 'pt' ? 'changes_pt' : 'changes_en'

  return (
    <Stack>
      <Card withBorder>
        <Stack>
          <Group justify="space-between" align="flex-start">
            <div>
              <Title order={3}>{t('privacy.policy.title')}</Title>
              <Text size="sm" c="dimmed" maw={680}>
                {t('privacy.policy.hint')}
              </Text>
            </div>
            {current ? (
              <Stack gap={4} align="flex-end">
                <Badge color="green" variant="light" size="lg">
                  {t('privacy.policy.inForce', {
                    version: current.version,
                    date: fullDate(current.published_at, i18n.language),
                  })}
                </Badge>
                <Text size="xs" c="dimmed">
                  {t('privacy.policy.acceptedBy', {
                    count: panel.accepted_by,
                    total: panel.members,
                  })}
                </Text>
              </Stack>
            ) : (
              <Badge color="yellow" variant="light" size="lg">
                {t('privacy.policy.none')}
              </Badge>
            )}
          </Group>
          <SegmentedControl
            value={language}
            onChange={(value) => setLanguage(value as 'pt' | 'en')}
            data={[
              { value: 'pt', label: t('privacy.policy.portuguese') },
              { value: 'en', label: t('privacy.policy.english') },
            ]}
            style={{ alignSelf: 'flex-start' }}
          />
          {preview ? (
            <Card withBorder padding="md">
              <Markdown>{values[content] || t('privacy.policy.emptyPreview')}</Markdown>
            </Card>
          ) : (
            <Textarea
              label={t(`privacy.policy.text_${language}`)}
              description={t('platformLegal.markdownHint')}
              autosize
              minRows={10}
              maxRows={24}
              value={values[content]}
              onChange={(e) => set(content)(e.currentTarget.value)}
              error={errors[content]}
            />
          )}
          {current && (
            <TextInput
              label={t(`privacy.policy.changes_${language}`)}
              description={t('privacy.policy.changesHint')}
              maxLength={1000}
              value={values[changes]}
              onChange={(e) => set(changes)(e.currentTarget.value)}
              error={errors[changes]}
            />
          )}
          <Group justify="space-between" align="center">
            <Text size="xs" c="dimmed" style={{ flex: 1, minWidth: 220 }}>
              {t('privacy.policy.bothLanguages')}
            </Text>
            <Group gap="xs">
              <Button variant="default" onClick={() => setPreview((p) => !p)}>
                {t(preview ? 'privacy.policy.edit' : 'privacy.policy.preview')}
              </Button>
              <Button onClick={() => validate() && setConfirming(true)}>
                {t('privacy.policy.publish', { version: nextVersion })}
              </Button>
            </Group>
          </Group>
        </Stack>
      </Card>
      {panel.versions.length > 0 && (
        <Card withBorder>
          <Stack gap="xs">
            <Title order={4}>{t('privacy.policy.versions')}</Title>
            {panel.versions.map((v) => (
              <Group key={v.version} justify="space-between">
                <Text size="sm">
                  {t('privacy.policy.versionLine', {
                    version: v.version,
                    date: fullDate(v.published_at, i18n.language),
                  })}
                </Text>
                <Button variant="subtle" size="xs" onClick={() => setReading(v.version)}>
                  {t('privacy.policy.read')}
                </Button>
              </Group>
            ))}
          </Stack>
        </Card>
      )}
      <Modal
        opened={confirming}
        onClose={() => setConfirming(false)}
        title={t('privacy.policy.publish', { version: nextVersion })}
      >
        <Stack>
          <Text>{t(current ? 'privacy.policy.confirmNew' : 'privacy.policy.confirmFirst')}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirming(false)}>
              {t('common.cancel')}
            </Button>
            <Button loading={busy} onClick={() => void publish()}>
              {t('privacy.policy.publish', { version: nextVersion })}
            </Button>
          </Group>
        </Stack>
      </Modal>
      <VersionModal libraryId={libraryId} version={reading} onClose={() => setReading(null)} />
    </Stack>
  )
}

function VersionModal({
  libraryId,
  version,
  onClose,
}: {
  libraryId: number
  version: number | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { data, error } = useApiData(
    () => (version === null ? Promise.resolve(null) : privacyApi.version(libraryId, version)),
    `${libraryId}/${version ?? ''}`,
  )
  const shown = data && data.version === version ? data : null
  return (
    <Modal
      opened={version !== null}
      onClose={onClose}
      size="lg"
      title={t('privacy.member.policyLink', { version: version ?? '' })}
    >
      {error && !shown ? (
        <Alert color="red">{t('privacy.loadError')}</Alert>
      ) : shown ? (
        <Stack>
          {shown.changes && (
            <Alert color="lilac" title={t('privacy.prompt.changes', { version: shown.version })}>
              {shown.changes}
            </Alert>
          )}
          <Markdown>{shown.content}</Markdown>
        </Stack>
      ) : (
        <Loader />
      )}
    </Modal>
  )
}

// --- DPO ------------------------------------------------------------------------------------

function DpoTab({ libraryId }: { libraryId: number }) {
  const { t } = useTranslation()
  const { data, error } = useApiData(() => privacyApi.dpo(libraryId), `${libraryId}`)
  if (error) return <Alert color="red">{t('privacy.loadError')}</Alert>
  if (!data) return <Loader />
  return <DpoForm libraryId={libraryId} initial={data.dpo} />
}

function DpoForm({ libraryId, initial }: { libraryId: number; initial: Dpo | null }) {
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
      const result = await privacyApi.saveDpo(libraryId, values)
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
