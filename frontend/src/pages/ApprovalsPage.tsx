import {
  Alert,
  Button,
  Card,
  Checkbox,
  Divider,
  Group,
  Loader,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  Textarea,
  Title,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { ApiError } from '../api/client'
import { librariesApi, type MembershipRequest } from '../api/libraries'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { formatCpf, formatPhone } from '../utils/br'

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm">{value}</Text>
    </div>
  )
}

/** Staff approve or refuse members aged 15-17 after meeting their legal guardian. */
export function ApprovalsPage() {
  const { t, i18n } = useTranslation()
  const { refresh } = useAuth()
  const libraryId = Number(useParams().libraryId)
  const { data, error, reload } = useApiData(() => librariesApi.requests(libraryId), String(libraryId))
  const [approving, setApproving] = useState<MembershipRequest | null>(null)
  const [rejecting, setRejecting] = useState<MembershipRequest | null>(null)
  const [authorized, setAuthorized] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)

  function close() {
    setApproving(null)
    setRejecting(null)
    setAuthorized(false)
    setReason('')
  }

  async function decide(action: () => Promise<void>, message: string) {
    setBusy(true)
    try {
      await action()
      notifications.show({ color: 'green', message })
      close()
      reload()
      await refresh() // updates the menu badge
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
      reload()
    } finally {
      setBusy(false)
    }
  }

  const date = (iso: string) =>
    new Date(iso.length === 10 ? `${iso}T12:00:00` : iso).toLocaleDateString(i18n.resolvedLanguage)

  return (
    <Stack py="md">
      <Title order={2}>{t('approvals.title')}</Title>
      <Text c="dimmed">{t('approvals.subtitle')}</Text>

      {error ? (
        <Alert color="red">{t('errors.unexpected')}</Alert>
      ) : data === null ? (
        <Loader />
      ) : data.length === 0 ? (
        <Text c="dimmed">{t('approvals.empty')}</Text>
      ) : (
        data.map((request) => (
          <Card key={request.id} withBorder>
            <Stack gap="sm">
              <Group justify="space-between">
                <Title order={4}>{request.member.full_name}</Title>
                <Text size="sm" c="dimmed">
                  {t('approvals.requestedOn', { date: date(request.created_at) })}
                </Text>
              </Group>
              <SimpleGrid cols={{ base: 2, sm: 4 }}>
                <Field label={t('fields.cpf')} value={formatCpf(request.member.cpf)} />
                <Field
                  label={t('fields.birthDate')}
                  value={t('approvals.birthAge', {
                    date: date(request.member.birth_date),
                    count: request.member.age,
                  })}
                />
                <Field label={t('fields.email')} value={request.member.email} />
                <Field label={t('fields.phone')} value={formatPhone(request.member.phone)} />
              </SimpleGrid>
              <Divider label={t('approvals.guardian')} labelPosition="left" />
              {request.guardian ? (
                <SimpleGrid cols={{ base: 2, sm: 4 }}>
                  <Field
                    label={t('fields.fullName')}
                    value={`${request.guardian.full_name} (${request.guardian.relationship_display})`}
                  />
                  <Field label={t('fields.cpf')} value={formatCpf(request.guardian.cpf)} />
                  <Field label={t('fields.email')} value={request.guardian.email} />
                  <Field label={t('fields.phone')} value={formatPhone(request.guardian.phone)} />
                </SimpleGrid>
              ) : (
                <Alert color="yellow">{t('approvals.noGuardian')}</Alert>
              )}
              <Group justify="flex-end">
                <Button variant="light" color="red" onClick={() => setRejecting(request)}>
                  {t('approvals.reject')}
                </Button>
                <Button onClick={() => setApproving(request)} disabled={!request.guardian}>
                  {t('approvals.approve')}
                </Button>
              </Group>
            </Stack>
          </Card>
        ))
      )}

      <Modal opened={approving !== null} onClose={close} title={t('approvals.approveTitle')}>
        <Stack>
          <Text size="sm">
            {t('approvals.approveText', {
              member: approving?.member.full_name,
              guardian: approving?.guardian?.full_name,
            })}
          </Text>
          <Checkbox
            label={t('approvals.authorizedInPerson')}
            checked={authorized}
            onChange={(e) => setAuthorized(e.currentTarget.checked)}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              {t('common.cancel')}
            </Button>
            <Button
              disabled={!authorized}
              loading={busy}
              onClick={() =>
                approving &&
                void decide(
                  () => librariesApi.approveRequest(libraryId, approving.id),
                  t('approvals.approved', { name: approving.member.full_name }),
                )
              }
            >
              {t('approvals.approve')}
            </Button>
          </Group>
        </Stack>
      </Modal>

      <Modal opened={rejecting !== null} onClose={close} title={t('approvals.rejectTitle')}>
        <Stack>
          <Textarea
            label={t('approvals.reason')}
            description={t('approvals.reasonHint')}
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            maxLength={500}
            rows={3}
            withAsterisk
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              disabled={!reason.trim()}
              loading={busy}
              onClick={() =>
                rejecting &&
                void decide(
                  () => librariesApi.rejectRequest(libraryId, rejecting.id, reason.trim()),
                  t('approvals.rejected', { name: rejecting.member.full_name }),
                )
              }
            >
              {t('approvals.reject')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  )
}
