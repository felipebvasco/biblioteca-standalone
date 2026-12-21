import { Alert, Button, Group, Modal, Stack, Text, Textarea } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { librariesApi } from '../api/libraries'
import type { MemberBlock } from '../api/loans'
import { fullDate, todayIso } from '../utils/dates'
import { DateField } from './DateField'

const REASON_MAX = 500

interface Props {
  libraryId: number
  member: { id: number; full_name: string; is_minor: boolean }
  block: MemberBlock | null
  pastBlocks: MemberBlock[]
  onChange: () => void
}

/** In the Balcão member panel: the member's block, with buttons to block or lift it. */
export function MemberBlockSection({ libraryId, member, block, pastBlocks, onChange }: Props) {
  const { t, i18n } = useTranslation()
  const language = i18n.language
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [endsOn, setEndsOn] = useState('')
  const [errors, setErrors] = useState<{ reason?: string; ends_on?: string }>({})
  const [busy, setBusy] = useState(false)
  const [showPast, setShowPast] = useState(false)

  function close() {
    setOpen(false)
    setReason('')
    setEndsOn('')
    setErrors({})
  }

  async function run(action: () => Promise<unknown>, message: string) {
    setBusy(true)
    try {
      await action()
      notifications.show({ color: 'green', message })
      close()
      onChange()
    } catch (err) {
      if (err instanceof ApiError) {
        const { reason: reasonError, ends_on: endsOnError } = err.fieldErrors
        if (reasonError || endsOnError) {
          setErrors({ reason: reasonError, ends_on: endsOnError })
          return
        }
      }
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
    }
  }

  const blockAction = () =>
    run(
      () =>
        librariesApi.block(libraryId, member.id, {
          reason: reason.trim(),
          ends_on: endsOn || null,
        }),
      t('blocks.blocked', { name: member.full_name }),
    )

  return (
    <>
      {block ? (
        <Alert color="red" title={t('blocks.panelTitle')}>
          <Stack gap="xs">
            <Text size="sm">
              {block.ends_on
                ? t('blocks.until', { date: fullDate(block.ends_on, language) })
                : t('blocks.untilLifted')}
            </Text>
            <Text size="sm">{t('blocks.reason', { reason: block.reason })}</Text>
            <Text size="xs" c="dimmed">
              {t('blocks.by', {
                name: block.created_by,
                date: fullDate(block.created_at, language),
              })}
            </Text>
            <Group>
              <Button
                size="xs"
                variant="light"
                color="red"
                loading={busy}
                onClick={() =>
                  void run(
                    () => librariesApi.liftBlock(libraryId, block.id),
                    t('blocks.lifted', { name: member.full_name }),
                  )
                }
              >
                {t('blocks.lift')}
              </Button>
            </Group>
          </Stack>
        </Alert>
      ) : (
        <Group>
          <Button size="xs" variant="outline" color="red" onClick={() => setOpen(true)}>
            {t('blocks.block')}
          </Button>
        </Group>
      )}

      {pastBlocks.length > 0 && (
        <Stack gap={4}>
          <Button
            size="compact-xs"
            variant="subtle"
            color="gray"
            style={{ alignSelf: 'flex-start' }}
            onClick={() => setShowPast((v) => !v)}
            aria-expanded={showPast}
          >
            {t('blocks.past', { count: pastBlocks.length })}
          </Button>
          {showPast &&
            pastBlocks.map((past) => (
              <Text key={past.id} size="xs" c="dimmed">
                {fullDate(past.created_at, language)} · {past.reason} ·{' '}
                {past.lifted_at
                  ? t('blocks.liftedBy', {
                      name: past.lifted_by,
                      date: fullDate(past.lifted_at, language),
                    })
                  : t('blocks.ended', { date: fullDate(past.ends_on ?? past.created_at, language) })}
              </Text>
            ))}
        </Stack>
      )}

      <Modal opened={open} onClose={close} title={t('blocks.modalTitle', { name: member.full_name })}>
        <Stack>
          <Text size="sm">{t('blocks.effect')}</Text>
          <Textarea
            label={t('blocks.reasonLabel')}
            description={t('blocks.reasonHint')}
            required
            rows={3}
            maxLength={REASON_MAX}
            value={reason}
            error={errors.reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            data-autofocus
          />
          <DateField
            label={t('blocks.endsOnLabel')}
            description={t('blocks.endsOnHint')}
            min={todayIso()}
            w={220}
            value={endsOn}
            error={errors.ends_on}
            onChange={setEndsOn}
          />
          <Text size="xs" c="dimmed">
            {member.is_minor ? t('blocks.noticeMinor') : t('blocks.notice')}
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              loading={busy}
              disabled={!reason.trim()}
              onClick={() => void blockAction()}
            >
              {t('blocks.confirm')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  )
}
