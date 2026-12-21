import { Button, Group, Loader, NumberInput, Select, Stack, Switch, Table, Text, Title } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import {
  ACQUISITIONS,
  COPY_CONDITIONS,
  catalogApi,
  formatRegistration,
  type Acquisition,
  type Copy,
  type CopyCondition,
} from '../api/catalog'
import { useApiData } from '../hooks/useApiData'
import { DateField } from './DateField'
import { HistoryIcon, PlusIcon } from './icons'
import { CopyHistoryModal } from './CopyHistoryModal'

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback
}

interface CopiesSectionProps {
  /** Changes when the item changes, to reload its copies. */
  cacheKey: string
  load: () => Promise<Copy[]>
  add: (data: { count: number; acquisition: Acquisition; acquired_on: string | null }) => Promise<Copy[]>
  libraryId: number
  onChange: () => void
}

/** Copies of a book or a magazine issue: condition, active, and adding more (staff). */
export function CopiesSection({ cacheKey, load, add: addCopies, libraryId, onChange }: CopiesSectionProps) {
  const { t } = useTranslation()
  const { data: copies, reload } = useApiData(load, cacheKey)
  const [historyOf, setHistoryOf] = useState<Copy | null>(null)
  const [count, setCount] = useState<number | string>(1)
  const [acquisition, setAcquisition] = useState<Acquisition>('purchase')
  const [acquiredOn, setAcquiredOn] = useState('')
  const [adding, setAdding] = useState(false)

  function refresh() {
    reload()
    onChange()
  }

  async function add() {
    setAdding(true)
    try {
      const created = await addCopies({
        count: Number(count) || 1,
        acquisition,
        acquired_on: acquiredOn || null,
      })
      notifications.show({
        color: 'green',
        message: t('catalog.copiesAdded', {
          count: created.length,
          numbers: created.map((c) => formatRegistration(c.registration_number)).join(', '),
        }),
      })
      setCount(1)
      refresh()
    } catch (err) {
      notifications.show({ color: 'red', message: errorMessage(err, t('errors.unexpected')) })
    } finally {
      setAdding(false)
    }
  }

  async function update(copy: Copy, data: Partial<Pick<Copy, 'condition' | 'is_active'>>) {
    try {
      await catalogApi.updateCopy(libraryId, copy.id, data)
      refresh()
    } catch (err) {
      notifications.show({ color: 'red', message: errorMessage(err, t('errors.unexpected')) })
    }
  }

  return (
    <Stack>
        <Title order={4}>{t('catalog.copies')}</Title>
        {copies === null ? (
          <Loader size="sm" />
        ) : copies.length === 0 ? (
          <Text c="dimmed">{t('catalog.noCopies')}</Text>
        ) : (
          <Table.ScrollContainer minWidth={560}>
            <Table verticalSpacing="xs">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('catalog.fields.registration')}</Table.Th>
                  <Table.Th>{t('catalog.fields.condition')}</Table.Th>
                  <Table.Th>{t('catalog.fields.acquisition')}</Table.Th>
                  <Table.Th>{t('catalog.fields.active')}</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {copies.map((copy) => (
                  <Table.Tr key={copy.id} style={{ opacity: copy.is_active ? 1 : 0.55 }}>
                    <Table.Td ff="monospace" fw={700}>
                      {formatRegistration(copy.registration_number)}
                    </Table.Td>
                    <Table.Td>
                      <Select
                        size="xs"
                        w={160}
                        aria-label={t('catalog.conditionOf', {
                          number: formatRegistration(copy.registration_number),
                        })}
                        data={COPY_CONDITIONS.map((c) => ({
                          value: c,
                          label: t(`catalog.condition.${c}`),
                        }))}
                        value={copy.condition}
                        allowDeselect={false}
                        onChange={(value) =>
                          value && void update(copy, { condition: value as CopyCondition })
                        }
                      />
                    </Table.Td>
                    <Table.Td>
                      <Text size="sm">
                        {t(`catalog.acquisition.${copy.acquisition}`)}
                        {copy.acquired_on &&
                          ` · ${new Date(`${copy.acquired_on}T12:00`).toLocaleDateString()}`}
                      </Text>
                    </Table.Td>
                    <Table.Td>
                      <Switch
                        aria-label={t('catalog.activeOf', {
                          number: formatRegistration(copy.registration_number),
                        })}
                        checked={copy.is_active}
                        onChange={(e) => void update(copy, { is_active: e.currentTarget.checked })}
                      />
                    </Table.Td>
                    <Table.Td>
                      <Button
                        size="compact-xs"
                        variant="subtle"
                        leftSection={<HistoryIcon size={14} />}
                        onClick={() => setHistoryOf(copy)}
                      >
                        {t('copyHistory.button')}
                      </Button>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        )}

        <Group align="flex-end" wrap="wrap">
          <NumberInput
            label={t('catalog.fields.copyCount')}
            min={1}
            max={50}
            w={110}
            value={count}
            onChange={setCount}
          />
          <Select
            label={t('catalog.fields.acquisition')}
            w={160}
            data={ACQUISITIONS.map((a) => ({ value: a, label: t(`catalog.acquisition.${a}`) }))}
            value={acquisition}
            allowDeselect={false}
            onChange={(value) => value && setAcquisition(value as Acquisition)}
          />
          <DateField
            label={t('catalog.fields.acquiredOn')}
            w={170}
            value={acquiredOn}
            onChange={setAcquiredOn}
          />
          <Button leftSection={<PlusIcon />} loading={adding} onClick={() => void add()}>
            {t('catalog.addCopies')}
          </Button>
        </Group>
        <Text size="xs" c="dimmed">
          {t('catalog.registrationHint')}
        </Text>
        {historyOf && (
          <CopyHistoryModal libraryId={libraryId} copy={historyOf} onClose={() => setHistoryOf(null)} />
        )}
      </Stack>
  )
}
