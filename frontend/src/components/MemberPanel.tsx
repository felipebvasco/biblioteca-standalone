import { Alert, Badge, Button, Card, Group, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { formatRegistration } from '../api/catalog'
import type { MemberPanel as MemberPanelData, StaffLoan } from '../api/loans'
import { formatCpf } from '../utils/br'
import { owedTotal } from '../utils/fines'
import { itemTitle } from '../utils/loans'
import { brl } from '../utils/money'
import { DueCountdown } from './DueCountdown'
import { MemberBlockSection } from './MemberBlockSection'
import { MemberAvatar, MemberCardSection } from './MemberCardSection'
import { StaffFineRow } from './StaffFineRow'

export interface LoanRowActions {
  onPickup: (loan: StaffLoan) => void
  onReturn: (loan: StaffLoan) => void
  onCancel: (loan: StaffLoan) => void
}

/** One member's loans, fines and block at this library: the Balcão panel (staff). */
export function MemberPanel({
  libraryId,
  panel,
  rowProps,
  onChange,
  onClose,
}: {
  libraryId: number
  panel: MemberPanelData
  rowProps: LoanRowActions
  onChange: () => void
  onClose?: () => void
}) {
  const { t } = useTranslation()
  return (
    <Stack gap="sm">
      <Group justify="space-between" wrap="nowrap" align="flex-start">
        <Group gap="sm" wrap="nowrap">
          <MemberAvatar libraryId={libraryId} member={panel.member} />
          <div>
            <Group gap="xs">
              <Title order={4}>{panel.member.full_name}</Title>
              {panel.member.is_minor && <Badge color="lilac">{t('circulation.minor')}</Badge>}
              {panel.block && <Badge color="red">{t('blocks.badge')}</Badge>}
            </Group>
            <Text size="sm" c="dimmed">
              CPF {formatCpf(panel.member.cpf)} ·{' '}
              {t('card.numberShort', { number: panel.card.number })} ·{' '}
              {t('circulation.itemsOf', {
                count: panel.loans.length,
                max: panel.max_active,
              })}
            </Text>
          </div>
        </Group>
        {/* In a pop-up the window's own X closes it, so the button is only shown inline. */}
        {onClose && (
          <Button variant="subtle" size="xs" onClick={onClose}>
            {t('circulation.close')}
          </Button>
        )}
      </Group>
      {panel.has_overdue && <Alert color="red">{t('circulation.memberOverdue')}</Alert>}
      <MemberBlockSection
        libraryId={libraryId}
        member={panel.member}
        block={panel.block}
        pastBlocks={panel.past_blocks}
        onChange={onChange}
      />
      {panel.fines.length > 0 && (
        <Stack gap="xs">
          <Text fw={700} size="sm">
            {t('fines.panelTitle', {
              amount: brl(owedTotal(panel.fines)),
            })}
          </Text>
          {panel.fines.map((fine) => (
            <StaffFineRow
              key={fine.id}
              libraryId={libraryId}
              fine={fine}
              showMember={false}
              onDone={onChange}
            />
          ))}
        </Stack>
      )}
      {panel.loans.length === 0 ? (
        <Text c="dimmed">{t('circulation.memberNothing')}</Text>
      ) : (
        panel.loans.map((loan) => (
          <LoanRow key={loan.id} loan={loan} showMember={false} {...rowProps} />
        ))
      )}
      <MemberCardSection
        libraryId={libraryId}
        member={panel.member}
        number={panel.card.number}
        onChange={onChange}
      />
    </Stack>
  )
}

export function LoanRow({
  loan,
  showMember,
  onPickup,
  onReturn,
  onCancel,
}: LoanRowActions & {
  loan: StaffLoan
  showMember: boolean
}) {
  const { t } = useTranslation()
  return (
    <Card withBorder p="sm">
      <Stack gap={6}>
        <div>
          <Text fw={700} size="sm">
            {formatRegistration(loan.registration_number)} · {itemTitle(loan, t)}
          </Text>
          {showMember && (
            <Text size="xs" c="dimmed">
              {loan.member.full_name} · CPF {formatCpf(loan.member.cpf)}
            </Text>
          )}
        </div>
        {loan.status === 'requested' ? (
          <DueCountdown date={loan.hold_until} kind="pickup" compact />
        ) : (
          loan.due_date && <DueCountdown date={loan.due_date} compact />
        )}
        <Group gap="xs">
          {loan.status === 'requested' ? (
            <>
              <Button size="xs" onClick={() => onPickup(loan)}>
                {t('circulation.confirmPickup')}
              </Button>
              <Button size="xs" variant="subtle" color="red" onClick={() => onCancel(loan)}>
                {t('circulation.cancelRequest')}
              </Button>
            </>
          ) : (
            <Button size="xs" onClick={() => onReturn(loan)}>
              {t('circulation.registerReturn')}
            </Button>
          )}
        </Group>
      </Stack>
    </Card>
  )
}
