import {
  Alert,
  Button,
  Divider,
  Grid,
  Group,
  Loader,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { librariesApi, type LibraryRegistration } from '../api/libraries'
import { useLibrary } from '../auth/useLibrary'
import { AddressFields, type AddressValues } from '../components/AddressFields'
import { useApiData } from '../hooks/useApiData'
import { formatCep, formatCnpj, formatPhone, normalizeCnpj, onlyDigits } from '../utils/br'

interface LibraryFormValues extends AddressValues {
  name: string
  cnpj: string
  phone: string
  email: string
}

function toFormValues(library: LibraryRegistration): LibraryFormValues {
  return {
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

/** Owners: the library's registration data (name, CNPJ, address and contact). */
export function LibraryDataPage() {
  const { t } = useTranslation()
  const { data, error } = useApiData(() => librariesApi.registration(), 'registration')

  return (
    <Stack>
      <div>
        <Title order={2}>{t('libraryData.title')}</Title>
        <Text c="dimmed">{t('libraryData.subtitle')}</Text>
      </div>
      {error ? <Alert color="red">{t('errors.unexpected')}</Alert> : null}
      {!data && !error && <Loader />}
      {data && <LibraryForm library={data} />}
    </Stack>
  )
}

function LibraryForm({ library }: { library: LibraryRegistration }) {
  const { t } = useTranslation()
  const { reload } = useLibrary()
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const required = (value: string) => (value.trim() ? null : t('validation.required'))

  const form = useForm<LibraryFormValues>({
    initialValues: toFormValues(library),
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
    },
  })

  // A save brings back the stored (normalized) values: show those.
  const { setValues, resetDirty } = form
  useEffect(() => {
    setValues(toFormValues(library))
    resetDirty()
  }, [library, setValues, resetDirty])

  async function handleSubmit(values: LibraryFormValues) {
    setError(null)
    setSaving(true)
    try {
      const saved = await librariesApi.updateRegistration({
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
      })
      form.setValues(toFormValues(saved))
      form.resetDirty()
      notifications.show({ color: 'green', message: t('libraryData.saved') })
      void reload()
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
        if (err.code) setError(err.message)
      } else {
        setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={form.onSubmit(handleSubmit)} noValidate>
      <Stack maw={860}>
        {error && <Alert color="yellow">{error}</Alert>}
        <Grid>
          <Grid.Col span={{ base: 12, sm: 8 }}>
            <TextInput
              label={t('fields.libraryName')}
              withAsterisk
              {...form.getInputProps('name')}
            />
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
        <Text size="sm" c="dimmed">
          {t('libraryData.brandingHint')}
        </Text>
        <Group justify="flex-end">
          <Button type="submit" loading={saving} disabled={!form.isDirty()}>
            {t('common.save')}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}
