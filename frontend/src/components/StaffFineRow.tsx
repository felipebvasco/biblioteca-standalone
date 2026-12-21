import {
  Alert,
  Anchor,
  Badge,
  Button,
  Card,
  Group,
  Modal,
  SegmentedControl,
  Stack,
  Text,
  Textarea,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatRegistration } from '../api/catalog'
import { ApiError } from '../api/client'
import { finesApi, type CounterMethod, type StaffFine } from '../api/fines'
import { formatCpf, formatPhone } from '../utils/br'
import { itemTitle } from '../utils/loans'
import { FINE_COLORS, fineReason, weeksSince } from '../utils/fines'
import { brl } from '../utils/money'

type Action = 'confirm' | 'pay' | 'waive'

/** A fine for staff, with what can be done next: confirm an online payment, register a
 * payment at the counter, or waive it (with a reason, kept in the audit log). */
export function StaffFineRow({
  libraryId,
  fine,
  showMember,
  onDone,
}: {
  libraryId: number
  fine: StaffFine
  showMember: boolean
  onDone: () => void
}) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const [action, setAction] = useState<Action | null>(null)
  const [method, setMethod] = useState<CounterMethod>('cash')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(language) : '—')
  const weeks = weeksSince(fine.created_at)

  function open(next: Action) {
    setError(null)
    setReason('')
    setAction(next)
  }

  async function run() {
    setBusy(true)
    setError(null)
    try {
      if (action === 'confirm') await finesApi.confirm(libraryId, fine.id)
      else if (action === 'pay') await finesApi.pay(libraryId, fine.id, method)
      else await finesApi.waive(libraryId, fine.id, reason.trim())
      notifications.show({ color: 'green', message: t(`fines.done.${action}`) })
      setAction(null)
      onDone()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setBusy(false)
    }
  }

  const settled = fine.status === 'paid' || fine.status === 'waived'

  return (
    <Card withBorder padding="sm">
      <Group justify="space-between" align="flex-start" wrap="wrap" gap="sm">
        <Stack gap={2} style={{ flex: 1, minWidth: 220 }}>
          {showMember && (
            <Text fw={700}>
              {fine.member.full_name}{' '}
              <Text span size="sm" c="dimmed" fw={400}>
                · CPF {formatCpf(fine.member.cpf)}
              </Text>
            </Text>
          )}
          <Text size="sm" fw={showMember ? 400 : 700}>
            {formatRegistration(fine.registration_number)} · {itemTitle(fine, t)}
          </Text>
          <Text size="sm" c="dimmed">
            {fineReason(fine, t)} · {t('fines.chargedOn', { date: day(fine.created_at) })}
            {!settled && weeks >= 1 && ` · ${t('fines.weeksOpen', { count: weeks })}`}
          </Text>
          {fine.billed_to_guardian && (
            <Text size="xs" c="dimmed">
              {t('fines.guardianBilled')}
            </Text>
          )}
          {fine.contact && (
            <Text size="sm">
              {t(fine.contact.is_guardian ? 'fines.contactGuardian' : 'fines.contactMember', {
                name: fine.contact.name,
              })}{' '}
              {fine.contact.phone && (
                <Anchor href={`tel:${fine.contact.phone}`} fw={700}>
                  {formatPhone(fine.contact.phone)}
                </Anchor>
              )}
              {fine.contact.email && ` · ${fine.contact.email}`}
            </Text>
          )}
          {settled && (
            <Text size="xs" c="dimmed">
              {fine.status === 'paid'
                ? t('fines.paidBy', {
                    method: t(`fines.method.${fine.payment_method || 'cash'}`),
                    date: day(fine.closed_at),
                    name: fine.handled_by || '—',
                  })
                : t('fines.waivedBy', {
                    reason: fine.waive_reason,
                    date: day(fine.closed_at),
                    name: fine.handled_by || '—',
                  })}
            </Text>
          )}
        </Stack>
        <Stack gap={6} align="flex-end">
          <Group gap="xs">
            <Badge color={FINE_COLORS[fine.status]} variant="light">
              {t(`fines.status.${fine.status}`)}
            </Badge>
            <Text fw={700}>{brl(fine.amount, language)}</Text>
          </Group>
          {!settled && (
            <Group gap="xs">
              {fine.status === 'pending' ? (
                <Button size="xs" onClick={() => open('confirm')}>
                  {t('fines.confirm')}
                </Button>
              ) : (
                <Button size="xs" onClick={() => open('pay')}>
                  {t('fines.registerPayment')}
                </Button>
              )}
              <Button size="xs" variant="subtle" color="gray" onClick={() => open('waive')}>
                {t('fines.waive')}
              </Button>
            </Group>
          )}
        </Stack>
      </Group>

      <Modal
        opened={action !== null}
        onClose={() => setAction(null)}
        title={action ? t(`fines.title.${action}`) : ''}
      >
        <Stack>
          <Text>
            {fine.member.full_name} · <b>{brl(fine.amount, language)}</b>
          </Text>
          {action === 'confirm' && <Text size="sm">{t('fines.confirmHint')}</Text>}
          {action === 'pay' && (
            <SegmentedControl
              fullWidth
              value={method}
              onChange={(value) => setMethod(value as CounterMethod)}
              data={(['cash', 'pix', 'card'] as const).map((m) => ({
                value: m,
                label: t(`fines.method.${m}`),
              }))}
              aria-label={t('fines.methodLabel')}
            />
          )}
          {action === 'waive' && (
            <Textarea
              label={t('fines.waiveReason')}
              description={t('fines.waiveHint')}
              value={reason}
              onChange={(e) => setReason(e.currentTarget.value)}
              maxLength={300}
              rows={3}
              data-autofocus
            />
          )}
          {error && <Alert color="red">{error}</Alert>}
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setAction(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              loading={busy}
              color={action === 'waive' ? 'gray' : undefined}
              disabled={action === 'waive' && reason.trim().length < 3}
              onClick={() => void run()}
            >
              {action ? t(`fines.title.${action}`) : ''}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Card>
  )
}
