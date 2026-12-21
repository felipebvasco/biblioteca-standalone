import {
  Alert,
  Badge,
  Button,
  Divider,
  Grid,
  Group,
  Loader,
  Modal,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { useDebouncedValue } from '@mantine/hooks'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { platformApi, type PlatformLibrary } from '../api/libraries'
import { AddressFields, type AddressValues } from '../components/AddressFields'
import { useApiData } from '../hooks/useApiData'
import { PersonInviteFields, type PersonInviteValues } from '../components/PersonInviteFields'
import {
  formatCep,
  formatCnpj,
  formatPhone,
  isValidCpf,
  normalizeCnpj,
  onlyDigits,
} from '../utils/br'

interface LibraryFormValues extends AddressValues {
  name: string
  cnpj: string
  phone: string
  email: string
  owner: PersonInviteValues
}

const EMPTY: LibraryFormValues = {
  name: '',
  cnpj: '',
  phone: '',
  email: '',
  cep: '',
  street: '',
  number: '',
  complement: '',
  neighborhood: '',
  city: '',
  state: '',
  owner: { cpf: '', full_name: '', email: '' },
}

function toFormValues(library: PlatformLibrary): LibraryFormValues {
  return {
    ...EMPTY,
    name: library.name,
    cnpj: formatCnpj(library.cnpj),
    phone: formatPhone(library.phone),
    email: library.email,
    cep: formatCep(library.cep),
    street: library.street,
    number: library.number,
    complement: library.complement,
    neighborhood: library.neighborhood,
    city: library.city,
    state: library.state,
  }
}

function LibraryFormModal({
  library,
  opened,
  onClose,
  onSaved,
}: {
  library: PlatformLibrary | null
  opened: boolean
  onClose: () => void
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const isNew = library === null
  const [error, setError] = useState<string | null>(null)
  const required = (value: string) => (value.trim() ? null : t('validation.required'))

  const form = useForm<LibraryFormValues>({
    initialValues: library ? toFormValues(library) : EMPTY,
    validate: {
      name: required,
      cnpj: (value) => (normalizeCnpj(value).length === 14 ? null : t('validation.cnpj')),
      phone: (value) => (onlyDigits(value).length >= 10 ? null : t('validation.phone')),
      email: (value) => (/^\S+@\S+\.\S+$/.test(value) ? null : t('validation.email')),
      cep: (value) => (onlyDigits(value).length === 8 ? null : t('validation.cep')),
      street: required,
      number: required,
      neighborhood: required,
      city: required,
      state: required,
      owner: {
        cpf: (value) => (!isNew || isValidCpf(value) ? null : t('validation.cpf')),
      },
    },
  })

  async function handleSubmit(values: LibraryFormValues) {
    setError(null)
    const data = {
      name: values.name.trim(),
      cnpj: normalizeCnpj(values.cnpj),
      phone: onlyDigits(values.phone),
      email: values.email.trim(),
      cep: onlyDigits(values.cep),
      street: values.street.trim(),
      number: values.number.trim(),
      complement: values.complement.trim(),
      neighborhood: values.neighborhood.trim(),
      city: values.city.trim(),
      state: values.state,
    }
    try {
      if (isNew) {
        await platformApi.createLibrary({
          ...data,
          owner: {
            cpf: onlyDigits(values.owner.cpf),
            full_name: values.owner.full_name.trim(),
            email: values.owner.email.trim(),
          },
        })
      } else {
        await platformApi.updateLibrary(library.id, data)
      }
      notifications.show({ color: 'green', message: t('platform.saved') })
      onSaved()
      onClose()
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        const errors: Record<string, string> = {}
        for (const [field, message] of Object.entries(err.fieldErrors)) errors[field] = message
        form.setErrors(errors)
        if (err.code) setError(err.message)
      } else {
        setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    }
  }

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={isNew ? t('platform.newLibrary') : t('platform.editLibrary')}
      size="xl"
    >
      <form onSubmit={form.onSubmit(handleSubmit)} noValidate>
        <Stack>
          {error && <Alert color="yellow">{error}</Alert>}
          <Grid>
            <Grid.Col span={{ base: 12, sm: 8 }}>
              <TextInput label={t('fields.libraryName')} withAsterisk {...form.getInputProps('name')} />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 4 }}>
              <TextInput
                label={t('fields.cnpj')}
                placeholder="00.000.000/0000-00"
                withAsterisk
                {...form.getInputProps('cnpj')}
                onChange={(e) => form.setFieldValue('cnpj', formatCnpj(e.currentTarget.value))}
              />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <TextInput
                label={t('fields.phone')}
                placeholder="(00) 0000-0000"
                withAsterisk
                {...form.getInputProps('phone')}
                onChange={(e) => form.setFieldValue('phone', formatPhone(e.currentTarget.value))}
              />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <TextInput
                label={t('fields.contactEmail')}
                type="email"
                withAsterisk
                {...form.getInputProps('email')}
              />
            </Grid.Col>
          </Grid>
          <Divider label={t('auth.register.address')} labelPosition="left" />
          <AddressFields form={form} />
          {isNew && (
            <>
              <Divider label={t('platform.firstOwner')} labelPosition="left" />
              <PersonInviteFields form={form} prefix="owner." />
            </>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={form.submitting}>
              {t('common.save')}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** Platform admin: create, edit, suspend and reactivate libraries. */
export function PlatformLibrariesPage() {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [query] = useDebouncedValue(search, 300)
  const { data: libraries, reload } = useApiData(() => platformApi.libraries(query), query)
  const [editing, setEditing] = useState<PlatformLibrary | null | undefined>(undefined)
  const [suspending, setSuspending] = useState<PlatformLibrary | null>(null)

  async function toggleActive(library: PlatformLibrary) {
    try {
      await platformApi.updateLibrary(library.id, { is_active: !library.is_active })
      reload()
    } catch {
      notifications.show({ color: 'red', message: t('errors.unexpected') })
    }
  }

  return (
    <Stack py="md">
      <Group justify="space-between">
        <Title order={2}>{t('platform.title')}</Title>
        <Button onClick={() => setEditing(null)}>{t('platform.newLibrary')}</Button>
      </Group>
      <TextInput
        placeholder={t('libraries.searchPlaceholder')}
        aria-label={t('libraries.searchPlaceholder')}
        value={search}
        onChange={(e) => setSearch(e.currentTarget.value)}
      />
      {libraries === null ? (
        <Loader />
      ) : libraries.length === 0 ? (
        <Text c="dimmed">{t('libraries.empty')}</Text>
      ) : (
        <Table.ScrollContainer minWidth={760}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('fields.libraryName')}</Table.Th>
                <Table.Th>{t('fields.cnpj')}</Table.Th>
                <Table.Th>{t('fields.city')}</Table.Th>
                <Table.Th>{t('platform.owners')}</Table.Th>
                <Table.Th>{t('staff.status')}</Table.Th>
                <Table.Th aria-label={t('common.actions')} />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {libraries.map((library) => (
                <Table.Tr key={library.id}>
                  <Table.Td>{library.name}</Table.Td>
                  <Table.Td>{formatCnpj(library.cnpj)}</Table.Td>
                  <Table.Td>
                    {library.city}/{library.state}
                  </Table.Td>
                  <Table.Td>{library.owners.map((o) => o.full_name).join(', ')}</Table.Td>
                  <Table.Td>
                    <Badge color={library.is_active ? 'green' : 'gray'}>
                      {library.is_active ? t('platform.active') : t('platform.suspended')}
                    </Badge>
                  </Table.Td>
                  <Table.Td>
                    <Group gap="xs" wrap="nowrap">
                      <Button size="xs" variant="light" onClick={() => setEditing(library)}>
                        {t('common.edit')}
                      </Button>
                      <Button
                        size="xs"
                        variant="subtle"
                        color={library.is_active ? 'red' : 'green'}
                        // Suspending locks everyone out, so it asks first; reactivating doesn't.
                        onClick={() =>
                          library.is_active ? setSuspending(library) : void toggleActive(library)
                        }
                      >
                        {library.is_active ? t('platform.suspend') : t('platform.reactivate')}
                      </Button>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <Modal
        opened={suspending !== null}
        onClose={() => setSuspending(null)}
        title={t('platform.suspendTitle', { name: suspending?.name ?? '' })}
      >
        <Stack>
          <Text size="sm">{t('platform.suspendText')}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setSuspending(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="red"
              onClick={() => {
                if (suspending) void toggleActive(suspending)
                setSuspending(null)
              }}
            >
              {t('platform.suspend')}
            </Button>
          </Group>
        </Stack>
      </Modal>
      <LibraryFormModal
        // A fresh form (and error state) each time the modal opens for another library.
        key={editing === undefined ? 'closed' : (editing?.id ?? 'new')}
        library={editing ?? null}
        opened={editing !== undefined}
        onClose={() => setEditing(undefined)}
        onSaved={reload}
      />
    </Stack>
  )
}
