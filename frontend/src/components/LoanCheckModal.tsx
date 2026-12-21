import {
  Alert,
  Button,
  Group,
  Modal,
  NumberInput,
  Select,
  Stack,
  Switch,
  Text,
  TextInput,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { COPY_CONDITIONS, formatRegistration, type CopyCondition } from '../api/catalog'
import { ApiError } from '../api/client'
import { loansApi, type StaffLoan } from '../api/loans'
import { itemTitle } from '../utils/loans'
import { brl, MONEY_INPUT } from '../utils/money'

export type Check = { loan: StaffLoan; action: 'pickup' | 'return' }

/** Confirm a pickup or a return, checking the copy's condition (the last one found). */
export function LoanCheckModal({
  libraryId,
  check,
  onClose,
  onDone,
}: {
  libraryId: number
  check: Check
  onClose: () => void
  onDone: () => void
}) {
  const { t } = useTranslation()
  const { loan, action } = check
  const [condition, setCondition] = useState<CopyCondition>(loan.condition)
  const [notes, setNotes] = useState('')
  // Damaged or lost at the return: a replacement fee, pre-filled with the item's value.
  const [charge, setCharge] = useState(true)
  const [chargeAmount, setChargeAmount] = useState<number | string>(
    Number(loan.replacement_value),
  )
  const returning = action === 'return'
  const asksCharge = returning && (condition === 'damaged' || condition === 'lost')
  const lateFee = returning ? Number(loan.accrued_fee ?? 0) : 0
  const damageFee = asksCharge && charge ? Number(chargeAmount || 0) : 0
  const total = Math.max(lateFee, damageFee)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function confirm() {
    setBusy(true)
    setError(null)
    try {
      const data = { condition, notes: notes.trim() }
      if (action === 'pickup') await loansApi.pickup(libraryId, loan.id, data)
      else {
        const charge = asksCharge ? damageFee : null
        await loansApi.giveBack(libraryId, loan.id, { ...data, charge })
      }
      notifications.show({
        color: 'green',
        message:
          t(action === 'pickup' ? 'circulation.pickedUp' : 'circulation.returned', {
            name: loan.member.full_name,
          }) + (total > 0 ? ' ' + t('fines.charged', { amount: brl(total) }) : ''),
      })
      onDone()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t(action === 'pickup' ? 'circulation.confirmPickup' : 'circulation.registerReturn')}
    >
      <Stack>
        <div>
          <Text fw={700}>
            {formatRegistration(loan.registration_number)} · {itemTitle(loan, t)}
          </Text>
          <Text size="sm" c="dimmed">
            {loan.member.full_name}
          </Text>
        </div>
        <Select
          label={t('circulation.conditionNow')}
          description={t('circulation.conditionHint')}
          data={COPY_CONDITIONS.map((c) => ({ value: c, label: t(`catalog.condition.${c}`) }))}
          value={condition}
          allowDeselect={false}
          onChange={(value) => value && setCondition(value as CopyCondition)}
        />
        <TextInput
          label={t('catalog.fields.notes')}
          placeholder={t('circulation.notesPlaceholder')}
          value={notes}
          onChange={(e) => setNotes(e.currentTarget.value)}
        />
        {asksCharge && (
          <Stack gap="xs">
            <Switch
              label={t('fines.askCharge')}
              checked={charge}
              onChange={(e) => setCharge(e.currentTarget.checked)}
            />
            {charge && (
              <NumberInput
                label={t('fines.chargeAmount')}
                description={t('fines.chargeHint', { value: brl(loan.replacement_value) })}
                {...MONEY_INPUT}
                min={0}
                value={chargeAmount}
                onChange={setChargeAmount}
              />
            )}
          </Stack>
        )}
        {returning && condition === 'lost' && (
          <Alert color="orange">{t('fines.lostHint')}</Alert>
        )}
        {returning && (lateFee > 0 || damageFee > 0) && (
          <Alert color="yellow" title={t('fines.willCharge', { amount: brl(total) })}>
            {lateFee > 0 && (
              <Text size="sm">
                {t('fines.lateLine', { amount: brl(lateFee) })}
              </Text>
            )}
            {damageFee > 0 && (
              <Text size="sm">
                {t(condition === 'lost' ? 'fines.lostLine' : 'fines.damageLine', {
                  amount: brl(damageFee),
                })}
              </Text>
            )}
            {lateFee > 0 && damageFee > 0 && (
              <Text size="sm" c="dimmed">
                {t('fines.highestOnly')}
              </Text>
            )}
          </Alert>
        )}
        {error && <Alert color="red">{error}</Alert>}
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button loading={busy} onClick={() => void confirm()}>
            {t(action === 'pickup' ? 'circulation.confirmPickup' : 'circulation.registerReturn')}
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
