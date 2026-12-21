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
  Select,
  Stack,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { privacyApi, type LibraryPrivacy, type MyDataRequest } from '../api/privacy'
import { useAuth } from '../auth/useAuth'
import { DpoContact } from '../components/DpoContact'
import { Markdown } from '../components/Markdown'
import { PolicyAcceptModal } from '../components/PolicyPrompt'
import { useApiData } from '../hooks/useApiData'
import { fullDate } from '../utils/dates'
import { statusColor } from '../utils/privacy'

const DESCRIPTION_MAX = 2000

/** A library's privacy page for its members: requests about their data, DPO and policy. */
export function MemberPrivacyPage() {
  const { t } = useTranslation()
  const libraryId = Number(useParams().libraryId)
  const { user } = useAuth()
  // Reloads when the policy is accepted elsewhere (the prompt shown over every page).
  const pending = user?.memberships.find((m) => m.library_id === libraryId)?.policy_pending
  const { data, error, reload } = useApiData(
    () => privacyApi.info(libraryId).then((info) => ({ libraryId, info })),
    `member-privacy/${libraryId}/${pending}`,
  )
  const info = data?.libraryId === libraryId ? data.info : null

  if (error) return <Alert color="red">{t('privacy.loadError')}</Alert>
  if (!info) return <Loader />

  return (
    <Stack py="md">
      <div>
        <Anchor component={Link} to={`/libraries/${libraryId}`} size="sm">
          {info.library.name}
        </Anchor>
        <Title order={2}>{t('privacy.member.title')}</Title>
        <Text c="dimmed">{t('privacy.member.subtitle')}</Text>
      </div>
      <PolicyStatus info={info} onAccepted={reload} />
      <Grid gap="lg">
        <Grid.Col span={{ base: 12, md: 8 }}>
          {info.can_request ? (
            <RequestForm info={info} onSent={reload} />
          ) : (
            <Alert color="gray">{t('privacy.member.notMember')}</Alert>
          )}
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder>
            <Stack gap="sm">
              {info.dpo ? (
                <DpoContact dpo={info.dpo} />
              ) : (
                <Text size="sm">
                  {info.library.email
                    ? t('privacy.member.noDpo', { email: info.library.email })
                    : t('privacy.member.noDpoNoEmail')}
                </Text>
              )}
              <PolicyLink info={info} />
            </Stack>
          </Card>
        </Grid.Col>
      </Grid>
      {info.can_request && <MyRequests requests={info.requests} />}
    </Stack>
  )
}

function PolicyStatus({ info, onAccepted }: { info: LibraryPrivacy; onAccepted: () => void }) {
  const { t } = useTranslation()
  const { refresh } = useAuth()
  const [open, setOpen] = useState(false)
  if (!info.policy || !info.is_member || info.accepted_at) return null
  return (
    <>
      <Alert color="yellow" title={t('privacy.prompt.title')}>
        <Stack gap="xs" align="flex-start">
          <Text size="sm">{t('privacy.prompt.blocked')}</Text>
          <Button size="sm" onClick={() => setOpen(true)}>
            {t('privacy.member.review')}
          </Button>
        </Stack>
      </Alert>
      <PolicyAcceptModal
        libraryId={info.library.id}
        libraryName={info.library.name}
        policy={info.policy}
        opened={open}
        onClose={() => setOpen(false)}
        onAccepted={async () => {
          setOpen(false)
          onAccepted()
          await refresh()
        }}
        onChanged={onAccepted}
      />
    </>
  )
}

function PolicyLink({ info }: { info: LibraryPrivacy }) {
  const { t, i18n } = useTranslation()
  const [open, setOpen] = useState(false)
  if (!info.policy) {
    return (
      <Text size="sm" c="dimmed">
        {t('privacy.member.noPolicy')}
      </Text>
    )
  }
  return (
    <Stack gap={2}>
      <Anchor component="button" type="button" fw={700} size="sm" onClick={() => setOpen(true)}>
        {t('privacy.member.policyLink', { version: info.policy.version })}
      </Anchor>
      <Text size="xs" c="dimmed">
        {[
          info.accepted_at &&
            t('privacy.member.acceptedOn', { date: fullDate(info.accepted_at, i18n.language) }),
          t('privacy.member.complements'),
        ]
          .filter(Boolean)
          .join(' ')}
      </Text>
      <Modal
        opened={open}
        onClose={() => setOpen(false)}
        title={t('privacy.member.policyLink', { version: info.policy.version })}
        size="lg"
      >
        <Markdown>{info.policy.content}</Markdown>
      </Modal>
    </Stack>
  )
}

function RequestForm({ info, onSent }: { info: LibraryPrivacy; onSent: () => void }) {
  const { t } = useTranslation()
  const [kind, setKind] = useState<string | null>(null)
  const [description, setDescription] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const needsDescription = info.kinds.find((k) => k.value === kind)?.description_required ?? true

  async function send() {
    const found: Record<string, string> = {}
    if (!kind) found.kind = t('privacy.member.chooseKind')
    if (needsDescription && !description.trim()) found.description = t('validation.required')
    setErrors(found)
    if (Object.keys(found).length > 0 || !kind) return
    setBusy(true)
    try {
      await privacyApi.ask(info.library.id, { kind, description })
      notifications.show({ color: 'green', message: t('privacy.member.sent') })
      setKind(null)
      setDescription('')
      onSent()
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        setErrors(err.fieldErrors)
      } else {
        setErrors({ form: err instanceof ApiError ? err.message : t('errors.unexpected') })
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card withBorder>
      <Stack>
        <Title order={3}>{t('privacy.member.formTitle')}</Title>
        <Select
          label={t('privacy.member.kind')}
          placeholder={t('privacy.member.chooseKind')}
          data={info.kinds.map(({ value, label }) => ({ value, label }))}
          value={kind}
          onChange={setKind}
          error={errors.kind}
          allowDeselect={false}
        />
        <Textarea
          label={t('privacy.member.description')}
          required={needsDescription}
          description={needsDescription ? undefined : t('privacy.member.descriptionOptional')}
          placeholder={t('privacy.member.descriptionHint')}
          autosize
          minRows={4}
          maxLength={DESCRIPTION_MAX}
          value={description}
          onChange={(e) => setDescription(e.currentTarget.value)}
          error={errors.description}
        />
        {errors.form && <Alert color="red">{errors.form}</Alert>}
        <Group justify="space-between" align="center">
          <Text size="sm" c="dimmed" style={{ flex: 1, minWidth: 220 }}>
            {t('privacy.member.deadline')}
          </Text>
          <Button loading={busy} onClick={() => void send()}>
            {t('privacy.member.send')}
          </Button>
        </Group>
        <Text size="xs" c="dimmed">
          {t('privacy.member.profileHint')}{' '}
          <Anchor component={Link} to="/profile" size="xs">
            {t('nav.profile')}
          </Anchor>
        </Text>
      </Stack>
    </Card>
  )
}

function MyRequests({ requests }: { requests: MyDataRequest[] }) {
  const { t, i18n } = useTranslation()
  return (
    <Card withBorder>
      <Stack>
        <Title order={3}>{t('privacy.member.myRequests')}</Title>
        {requests.length === 0 ? (
          <Text c="dimmed">{t('privacy.member.noRequests')}</Text>
        ) : (
          requests.map((request) => {
            const closed = request.closed_at !== null
            return (
              <Card key={request.id} withBorder padding="sm">
                <Stack gap={6}>
                  <Group justify="space-between" gap="xs">
                    <Text fw={700}>{request.kind_label}</Text>
                    <Badge color={statusColor(request.status)} variant="light">
                      {closed && request.closed_at
                        ? t('privacy.member.closedOn', {
                            status: request.status_label,
                            date: fullDate(request.closed_at, i18n.language),
                          })
                        : t('privacy.member.dueBy', {
                            status: request.status_label,
                            date: fullDate(request.due_on, i18n.language),
                          })}
                    </Badge>
                  </Group>
                  <Text size="sm" c="dimmed">
                    {t('privacy.member.sentOn', {
                      date: fullDate(request.created_at, i18n.language),
                    })}
                  </Text>
                  <Text size="sm" style={{ whiteSpace: 'pre-line' }}>
                    {request.description}
                  </Text>
                  {request.answer && (
                    <Alert
                      color={request.status === 'refused' ? 'red' : 'green'}
                      title={t(
                        request.status === 'refused'
                          ? 'privacy.member.reason'
                          : 'privacy.member.answer',
                      )}
                    >
                      <Text size="sm" style={{ whiteSpace: 'pre-line' }}>
                        {request.answer}
                      </Text>
                    </Alert>
                  )}
                </Stack>
              </Card>
            )
          })
        )}
      </Stack>
    </Card>
  )
}
