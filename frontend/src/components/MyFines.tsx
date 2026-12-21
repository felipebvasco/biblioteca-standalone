import { Alert, Badge, Button, Card, Group, Modal, Stack, Text } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatRegistration } from '../api/catalog'
import { ApiError } from '../api/client'
import { finesApi, type Fine } from '../api/fines'
import { itemTitle } from '../utils/loans'
import { FINE_COLORS, fineReason, owedTotal } from '../utils/fines'
import { brl } from '../utils/money'

/** The member's fines: what is owed (with "Pagar online") and what was settled. */
export function MyFines({ fines, onChange }: { fines: Fine[]; onChange: () => void }) {
  const { t } = useTranslation()
  const owed = owedTotal(fines)
  if (fines.length === 0) {
    return (
      <Text c="dimmed" py="lg">
        {t('fines.myEmpty')}
      </Text>
    )
  }
  return (
    <Stack>
      {owed > 0 && (
        <Alert color="red" title={t('fines.owedTitle', { amount: brl(owed) })}>
          {t('fines.owedHint')}
        </Alert>
      )}
      {fines.map((fine) => (
        <FineCard key={fine.id} fine={fine} onChange={onChange} />
      ))}
    </Stack>
  )
}

function FineCard({ fine, onChange }: { fine: Fine; onChange: () => void }) {
  const { t, i18n } = useTranslation()
  const language = i18n.resolvedLanguage ?? 'pt-BR'
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString(language) : '—')

  async function pay() {
    setBusy(true)
    try {
      await finesApi.payOnline(fine.id)
      notifications.show({ color: 'green', message: t('fines.paidOnline') })
      onChange()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
      setConfirm(false)
    }
  }

  return (
    <Card>
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Stack gap={4} style={{ minWidth: 0 }}>
          <Text fw={700}>{itemTitle(fine, t)}</Text>
          <Text size="sm" c="dimmed">
            {fine.library.name} ·{' '}
            {t('myLoans.copy', { number: formatRegistration(fine.registration_number) })}
          </Text>
          <Text size="sm">{fineReason(fine, t)}</Text>
          <Text size="xs" c="dimmed">
            {t('fines.chargedOn', { date: day(fine.created_at) })}
            {fine.billed_to_guardian && ` · ${t('fines.guardianBilled')}`}
          </Text>
          {fine.status === 'pending' && (
            <Text size="xs" c="dimmed">
              {t('fines.pendingHint')}
            </Text>
          )}
          {fine.status === 'waived' && fine.waive_reason && (
            <Text size="xs" c="dimmed">
              {t('fines.waivedBecause', { reason: fine.waive_reason })}
            </Text>
          )}
        </Stack>
        <Stack gap={6} align="flex-end" style={{ flexShrink: 0 }}>
          <Text fw={700} size="lg">
            {brl(fine.amount, language)}
          </Text>
          <Badge color={FINE_COLORS[fine.status]} variant="light">
            {t(`fines.status.${fine.status}`)}
          </Badge>
          {fine.status === 'open' && (
            <Button size="xs" onClick={() => setConfirm(true)}>
              {t('fines.payOnline')}
            </Button>
          )}
        </Stack>
      </Group>
      <Modal opened={confirm} onClose={() => setConfirm(false)} title={t('fines.payOnline')}>
        <Stack>
          <Text>{t('fines.payOnlineConfirm', { amount: brl(fine.amount, language) })}</Text>
          <Alert color="blue">{t('fines.simulated')}</Alert>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirm(false)}>
              {t('common.cancel')}
            </Button>
            <Button loading={busy} onClick={() => void pay()}>
              {t('fines.pay', { amount: brl(fine.amount, language) })}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Card>
  )
}
