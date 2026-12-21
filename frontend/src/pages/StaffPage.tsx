import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Group,
  Loader,
  Menu,
  Modal,
  Select,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import type { StaffRole } from '../api/auth'
import { ApiError } from '../api/client'
import { librariesApi, type StaffEntry } from '../api/libraries'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { PersonInviteFields, type PersonInviteValues } from '../components/PersonInviteFields'
import { formatCpf, isValidCpf, onlyDigits } from '../utils/br'

const ROLES: StaffRole[] = ['owner', 'manager', 'worker']

function AddStaffModal({
  libraryId,
  opened,
  onClose,
  onAdded,
}: {
  libraryId: number
  opened: boolean
  onClose: () => void
  onAdded: () => void
}) {
  const { t } = useTranslation()
  const [error, setError] = useState<string | null>(null)
  const form = useForm<PersonInviteValues & { role: StaffRole }>({
    initialValues: { cpf: '', full_name: '', email: '', role: 'worker' },
    validate: { cpf: (value) => (isValidCpf(value) ? null : t('validation.cpf')) },
  })

  function close() {
    form.reset()
    setError(null)
    onClose()
  }

  async function handleSubmit(values: PersonInviteValues & { role: StaffRole }) {
    setError(null)
    try {
      await librariesApi.addStaff(libraryId, {
        cpf: onlyDigits(values.cpf),
        role: values.role,
        full_name: values.full_name.trim(),
        email: values.email.trim(),
      })
      notifications.show({ color: 'green', message: t('staff.added') })
      onAdded()
      close()
    } catch (err) {
      if (err instanceof ApiError) {
        const { cpf, email } = err.fieldErrors
        if (cpf || email) form.setErrors({ cpf, email })
        else setError(err.message)
      } else {
        setError(t('errors.unexpected'))
      }
    }
  }

  return (
    <Modal opened={opened} onClose={close} title={t('staff.addTitle')} size="lg">
      <form onSubmit={form.onSubmit(handleSubmit)} noValidate>
        <Stack>
          {error && <Alert color="yellow">{error}</Alert>}
          <PersonInviteFields form={form} />
          <Select
            label={t('staff.role')}
            allowDeselect={false}
            data={ROLES.map((role) => ({ value: role, label: t(`roles.${role}`) }))}
            {...form.getInputProps('role')}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={close}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={form.submitting}>
              {t('staff.add')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** Owner page: add people to the staff, change roles, deactivate, send password links. */
export function StaffPage() {
  const { t } = useTranslation()
  const { libraryId } = useParams()
  const id = Number(libraryId)
  const { user, refresh } = useAuth()
  const { data: staff, reload } = useApiData(() => librariesApi.staff(id), String(id))
  const [adding, setAdding] = useState(false)
  const libraryName = user?.staff_roles.find((s) => s.library_id === id)?.library_name

  async function update(entry: StaffEntry, data: { role?: StaffRole; is_active?: boolean }) {
    try {
      await librariesApi.updateStaff(id, entry.id, data)
      reload()
      // My own role may have changed (e.g. an owner stepping down).
      if (entry.user.cpf === user?.cpf) await refresh()
      notifications.show({ color: 'green', message: t('staff.updated') })
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    }
  }

  async function sendLink(entry: StaffEntry) {
    try {
      await librariesApi.sendPasswordLink(id, entry.id)
      notifications.show({ color: 'green', message: t('staff.linkSent', { email: entry.user.email }) })
    } catch {
      notifications.show({ color: 'red', message: t('errors.unexpected') })
    }
  }

  return (
    <Stack py="md">
      <Group justify="space-between">
        <div>
          <Title order={2}>{t('staff.title')}</Title>
          <Text c="dimmed">{libraryName}</Text>
        </div>
        <Button onClick={() => setAdding(true)}>{t('staff.add')}</Button>
      </Group>

      {staff === null ? (
        <Loader />
      ) : (
        <Table.ScrollContainer minWidth={640}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('fields.fullName')}</Table.Th>
                <Table.Th>{t('fields.cpf')}</Table.Th>
                <Table.Th>{t('fields.email')}</Table.Th>
                <Table.Th>{t('staff.role')}</Table.Th>
                <Table.Th>{t('staff.status')}</Table.Th>
                <Table.Th aria-label={t('common.actions')} />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {staff.map((entry) => (
                <Table.Tr key={entry.id} opacity={entry.is_active ? 1 : 0.6}>
                  <Table.Td>{entry.user.full_name}</Table.Td>
                  <Table.Td>{formatCpf(entry.user.cpf)}</Table.Td>
                  <Table.Td>{entry.user.email}</Table.Td>
                  <Table.Td>
                    <Select
                      size="xs"
                      w={150}
                      aria-label={t('staff.roleOf', { name: entry.user.full_name })}
                      allowDeselect={false}
                      disabled={!entry.is_active}
                      value={entry.role}
                      onChange={(role) => role && void update(entry, { role: role as StaffRole })}
                      data={ROLES.map((role) => ({ value: role, label: t(`roles.${role}`) }))}
                    />
                  </Table.Td>
                  <Table.Td>
                    {!entry.is_active ? (
                      <Badge color="gray">{t('staff.inactive')}</Badge>
                    ) : entry.invitation_pending ? (
                      <Badge color="yellow">{t('staff.pending')}</Badge>
                    ) : (
                      <Badge color="green">{t('staff.active')}</Badge>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Menu position="bottom-end" withinPortal>
                      <Menu.Target>
                        <ActionIcon
                          variant="subtle"
                          aria-label={t('staff.actionsFor', { name: entry.user.full_name })}
                        >
                          ⋯
                        </ActionIcon>
                      </Menu.Target>
                      <Menu.Dropdown>
                        {entry.is_active && entry.user.cpf !== user?.cpf && (
                          <Menu.Item onClick={() => void sendLink(entry)}>
                            {entry.invitation_pending ? t('staff.resendInvite') : t('staff.sendReset')}
                          </Menu.Item>
                        )}
                        {entry.is_active ? (
                          <Menu.Item color="red" onClick={() => void update(entry, { is_active: false })}>
                            {t('staff.deactivate')}
                          </Menu.Item>
                        ) : (
                          <Menu.Item onClick={() => void update(entry, { is_active: true })}>
                            {t('staff.reactivate')}
                          </Menu.Item>
                        )}
                      </Menu.Dropdown>
                    </Menu>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}

      <AddStaffModal
        libraryId={id}
        opened={adding}
        onClose={() => setAdding(false)}
        onAdded={reload}
      />
    </Stack>
  )
}
