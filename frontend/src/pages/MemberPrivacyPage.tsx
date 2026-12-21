import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  Select,
  Stack,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ApiError } from '../api/client'
import { privacyApi, type LibraryPrivacy, type MyDataRequest } from '../api/privacy'
import { DpoContact } from '../components/DpoContact'
import { useApiData } from '../hooks/useApiData'
import { fullDate } from '../utils/dates'
import { statusColor } from '../utils/privacy'

const DESCRIPTION_MAX = 2000

/** The privacy page for people with an account: requests about their data, DPO and policy. */
export function MemberPrivacyPage() {
  const { t } = useTranslation()
  const { data: info, error, reload } = useApiData(() => privacyApi.info(), 'member-privacy')

  if (error) return <Alert color="red">{t('privacy.loadError')}</Alert>
  if (!info) return <Loader />

  return (
    <Stack py="md">
      <div>
        <Anchor component={Link} to={'/library'} size="sm">
          {info.library.name}
        </Anchor>
        <Title order={2}>{t('privacy.member.title')}</Title>
        <Text c="dimmed">{t('privacy.member.subtitle')}</Text>
      </div>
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
              <PolicyLink />
            </Stack>
          </Card>
        </Grid.Col>
      </Grid>
      {info.can_request && <MyRequests requests={info.requests} />}
    </Stack>
  )
}

/** The library's privacy policy is one of the legal documents everyone accepts. */
function PolicyLink() {
  const { t } = useTranslation()
  return (
    <Stack gap={2}>
      <Anchor component={Link} to="/privacy" fw={700} size="sm">
        {t('privacy.member.policyLink')}
      </Anchor>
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
      await privacyApi.ask({ kind, description })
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
