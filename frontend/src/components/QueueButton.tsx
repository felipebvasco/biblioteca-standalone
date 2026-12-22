import { Badge, Button, Group, Loader, Modal, Stack, Table, Text } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { loansApi } from '../api/loans'
import { useApiData } from '../hooks/useApiData'
import { formatCpf } from '../utils/br'
import { ConfirmButton } from './ConfirmButton'

interface Props {
  kind: 'book' | 'issue'
  itemId: number
  length: number
  onChange: () => void
}

/** Staff: "Fila de espera (n)" on a book or issue page, opening its line. */
export function QueueButton({ kind, itemId, length, onChange }: Props) {
  const { t } = useTranslation()
  const [opened, setOpened] = useState(false)
  if (length === 0) return null
  return (
    <>
      <Button
        size="xs"
        variant="light"
        color="lilac"
        onClick={() => setOpened(true)}
        style={{ alignSelf: 'flex-start' }}
      >
        {t('line.staffButton', { count: length })}
      </Button>
      {opened && (
        <QueueModal
          kind={kind}
          itemId={itemId}
          onClose={() => setOpened(false)}
          onChange={onChange}
        />
      )}
    </>
  )
}

interface ModalProps {
  kind: 'book' | 'issue'
  itemId: number
  /** Shown in the title, e.g. on the Filas page. */
  title?: string
  onClose: () => void
  onChange: () => void
}

/** Staff: the waiting line of a book or issue, in order, with who cannot take a copy now. */
export function QueueModal({ kind, itemId, title, onClose, onChange }: ModalProps) {
  const { t, i18n } = useTranslation()
  const phone = useMediaQuery('(max-width: 48em)')
  const { data: line, reload } = useApiData(
    () => loansApi.queue(kind, itemId),
    `${kind}/${itemId}`,
  )
  const language = i18n.resolvedLanguage ?? 'pt-BR'

  async function remove(reservationId: number, name: string) {
    try {
      await loansApi.removeFromLine(reservationId)
      notifications.show({ color: 'green', message: t('line.removed', { name }) })
      reload()
      onChange()
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    }
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={title ? `${t('line.staffTitle')} · ${title}` : t('line.staffTitle')}
      size="xl"
      fullScreen={phone}
    >
      {line === null ? (
        <Loader />
      ) : line.length === 0 ? (
        <Text c="dimmed">{t('line.staffEmpty')}</Text>
      ) : (
        <Stack>
          <Text size="sm" c="dimmed">
            {t('line.staffHint')}
          </Text>
          <Table verticalSpacing="xs">
            <Table.Thead>
              <Table.Tr>
                <Table.Th w={40}>#</Table.Th>
                <Table.Th>{t('libraryLoans.member')}</Table.Th>
                <Table.Th>{t('line.since')}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {line.map((entry) => (
                <Table.Tr key={entry.id}>
                  <Table.Td fw={800}>{entry.position}º</Table.Td>
                  <Table.Td>
                    <Text size="sm" fw={700}>
                      {entry.member.full_name}
                    </Text>
                    <Text size="xs" c="dimmed">
                      CPF {formatCpf(entry.member.cpf)}
                    </Text>
                    {entry.blocked && (
                      <Badge color="yellow" variant="light" size="sm" mt={4}>
                        {t('line.skipped')}: {entry.blocked.message}
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Text size="sm">{new Date(entry.created_at).toLocaleDateString(language)}</Text>
                  </Table.Td>
                  <Table.Td>
                    <Group justify="flex-end">
                      <ConfirmButton
                        size="xs"
                        variant="subtle"
                        color="red"
                        title={t('line.removeTitle', { name: entry.member.full_name })}
                        text={t('line.removeText')}
                        confirmLabel={t('line.remove')}
                        onConfirm={() => remove(entry.id, entry.member.full_name)}
                      >
                        {t('line.remove')}
                      </ConfirmButton>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Stack>
      )}
    </Modal>
  )
}
