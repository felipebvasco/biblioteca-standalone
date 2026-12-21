import {
  Alert,
  Anchor,
  Button,
  Checkbox,
  Divider,
  Grid,
  Select,
  Stack,
  Text,
  TextInput,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { useState } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { authApi, type GuardianRelationship } from '../api/auth'
import { ApiError } from '../api/client'
import { legalApi } from '../api/legal'
import { AddressFields } from '../components/AddressFields'
import { AuthCard } from '../components/AuthCard'
import { PasswordInput } from '../components/PasswordInput'
import { useApiData } from '../hooks/useApiData'
import {
  ADULT_AGE,
  MINIMUM_AGE,
  ageOn,
  formatCpf,
  formatDate,
  formatPhone,
  isValidCpf,
  onlyDigits,
  parseBrDate,
} from '../utils/br'

interface RegisterValues {
  full_name: string
  cpf: string
  birth_date: string
  email: string
  phone: string
  cep: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
  password: string
  password_confirm: string
  accept_terms: boolean
  guardian: {
    full_name: string
    cpf: string
    phone: string
    email: string
    relationship: GuardianRelationship | ''
  }
}

/** Age from the typed birth date, or null while it is incomplete. */
function ageFromField(value: string): number | null {
  const iso = parseBrDate(value)
  return iso ? ageOn(iso) : null
}

function isMinorAge(age: number | null): boolean {
  return age !== null && age >= MINIMUM_AGE && age < ADULT_AGE
}

const RELATIONSHIPS: GuardianRelationship[] = ['mother', 'father', 'legal_guardian', 'other']

const MIN_PASSWORD_LENGTH = 10

export function RegisterPage() {
  const { t } = useTranslation()
  const [done, setDone] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  // The versions shown here are the ones the person accepts.
  const { data: documents, error: documentsError } = useApiData(legalApi.current)

  const required = (value: string) => (value.trim() ? null : t('validation.required'))

  const form = useForm<RegisterValues>({
    initialValues: {
      full_name: '',
      cpf: '',
      birth_date: '',
      email: '',
      phone: '',
      cep: '',
      street: '',
      number: '',
      complement: '',
      neighborhood: '',
      city: '',
      state: '',
      password: '',
      password_confirm: '',
      accept_terms: false,
      guardian: { full_name: '', cpf: '', phone: '', email: '', relationship: '' },
    },
    validate: {
      full_name: (value) =>
        value.trim().split(/\s+/).length >= 2 ? null : t('validation.fullName'),
      cpf: (value) => (isValidCpf(value) ? null : t('validation.cpf')),
      birth_date: (value) => {
        const age = ageFromField(value)
        if (age === null || age < 0) return t('validation.date')
        return age < MINIMUM_AGE ? t('validation.minimumAge', { count: MINIMUM_AGE }) : null
      },
      email: (value) => (/^\S+@\S+\.\S+$/.test(value) ? null : t('validation.email')),
      phone: (value) => (onlyDigits(value).length >= 10 ? null : t('validation.phone')),
      cep: (value) => (onlyDigits(value).length === 8 ? null : t('validation.cep')),
      street: required,
      number: required,
      neighborhood: required,
      city: required,
      state: required,
      password: (value) =>
        value.length >= MIN_PASSWORD_LENGTH
          ? null
          : t('validation.passwordLength', { count: MIN_PASSWORD_LENGTH }),
      password_confirm: (value, values) =>
        value === values.password ? null : t('validation.passwordMatch'),
      accept_terms: (value) => (value ? null : t('legal.mustAccept')),
      guardian: {
        // Only checked for people aged 15-17.
        full_name: (value, values) =>
          !isMinorAge(ageFromField(values.birth_date)) || value.trim().split(/\s+/).length >= 2
            ? null
            : t('validation.fullName'),
        cpf: (value, values) => {
          if (!isMinorAge(ageFromField(values.birth_date))) return null
          if (!isValidCpf(value)) return t('validation.cpf')
          return onlyDigits(value) === onlyDigits(values.cpf) ? t('guardian.notYourself') : null
        },
        phone: (value, values) =>
          !isMinorAge(ageFromField(values.birth_date)) || onlyDigits(value).length >= 10
            ? null
            : t('validation.phone'),
        email: (value, values) => {
          if (!isMinorAge(ageFromField(values.birth_date))) return null
          if (!/^\S+@\S+\.\S+$/.test(value)) return t('validation.email')
          return value.trim().toLowerCase() === values.email.trim().toLowerCase()
            ? t('guardian.ownEmail')
            : null
        },
        relationship: (value, values) =>
          !isMinorAge(ageFromField(values.birth_date)) || value ? null : t('validation.required'),
      },
    },
  })

  async function handleSubmit(values: RegisterValues) {
    setFormError(null)
    try {
      const response = await authApi.register({
        full_name: values.full_name.trim(),
        cpf: onlyDigits(values.cpf),
        birth_date: parseBrDate(values.birth_date) ?? '',
        email: values.email.trim(),
        phone: onlyDigits(values.phone),
        cep: onlyDigits(values.cep),
        street: values.street.trim(),
        number: values.number.trim(),
        complement: values.complement.trim(),
        neighborhood: values.neighborhood.trim(),
        city: values.city.trim(),
        state: values.state,
        password: values.password,
        accepted_document_ids: (documents ?? []).map((doc) => doc.id),
        ...(isMinorAge(ageFromField(values.birth_date)) && {
          guardian: {
            full_name: values.guardian.full_name.trim(),
            cpf: onlyDigits(values.guardian.cpf),
            phone: onlyDigits(values.guardian.phone),
            email: values.guardian.email.trim(),
            relationship: values.guardian.relationship as GuardianRelationship,
          },
        }),
      })
      setDone(response.detail)
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        const {
          non_field_errors: nonField,
          accepted_document_ids: documentsChanged,
          guardian: guardianError,
          ...fields
        } = err.fieldErrors
        form.setErrors(fields)
        const general = nonField ?? documentsChanged ?? guardianError
        if (general) setFormError(general)
      } else {
        setFormError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    }
  }

  const isMinor = isMinorAge(ageFromField(form.values.birth_date))

  if (done) {
    return (
      <AuthCard title={t('auth.register.doneTitle')}>
        <Alert color="green">{done}</Alert>
        <Text size="sm">{t('auth.register.doneHint')}</Text>
        <Anchor component={Link} to="/login">
          {t('auth.backToLogin')}
        </Anchor>
      </AuthCard>
    )
  }

  return (
    <AuthCard title={t('auth.register.title')} subtitle={t('auth.register.subtitle')} size="sm">
      <form onSubmit={form.onSubmit(handleSubmit)} noValidate>
        <Stack>
          {formError && <Alert color="red">{formError}</Alert>}

          <Divider label={t('auth.register.personalData')} labelPosition="left" />
          <TextInput
            label={t('fields.fullName')}
            autoComplete="name"
            withAsterisk
            {...form.getInputProps('full_name')}
          />
          <Grid>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <TextInput
                label={t('fields.cpf')}
                placeholder="000.000.000-00"
                inputMode="numeric"
                withAsterisk
                {...form.getInputProps('cpf')}
                onChange={(e) => form.setFieldValue('cpf', formatCpf(e.currentTarget.value))}
              />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <TextInput
                label={t('fields.birthDate')}
                placeholder={t('fields.datePlaceholder')}
                inputMode="numeric"
                autoComplete="bday"
                withAsterisk
                {...form.getInputProps('birth_date')}
                onChange={(e) =>
                  form.setFieldValue('birth_date', formatDate(e.currentTarget.value))
                }
              />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <TextInput
                label={t('fields.email')}
                type="email"
                autoComplete="email"
                withAsterisk
                {...form.getInputProps('email')}
              />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <TextInput
                label={t('fields.phone')}
                placeholder="(00) 00000-0000"
                inputMode="tel"
                autoComplete="tel-national"
                withAsterisk
                {...form.getInputProps('phone')}
                onChange={(e) => form.setFieldValue('phone', formatPhone(e.currentTarget.value))}
              />
            </Grid.Col>
          </Grid>

          {isMinor && (
            <>
              <Divider label={t('guardian.section')} labelPosition="left" />
              <Alert color="blue">{t('guardian.explanation')}</Alert>
              <Grid>
                <Grid.Col span={{ base: 12, sm: 8 }}>
                  <TextInput
                    label={t('guardian.fullName')}
                    withAsterisk
                    {...form.getInputProps('guardian.full_name')}
                  />
                </Grid.Col>
                <Grid.Col span={{ base: 12, sm: 4 }}>
                  <Select
                    label={t('guardian.relationship')}
                    data={RELATIONSHIPS.map((value) => ({
                      value,
                      label: t(`guardian.relationships.${value}`),
                    }))}
                    withAsterisk
                    {...form.getInputProps('guardian.relationship')}
                  />
                </Grid.Col>
                <Grid.Col span={{ base: 12, sm: 4 }}>
                  <TextInput
                    label={t('guardian.cpf')}
                    placeholder="000.000.000-00"
                    inputMode="numeric"
                    withAsterisk
                    {...form.getInputProps('guardian.cpf')}
                    onChange={(e) =>
                      form.setFieldValue('guardian.cpf', formatCpf(e.currentTarget.value))
                    }
                  />
                </Grid.Col>
                <Grid.Col span={{ base: 12, sm: 4 }}>
                  <TextInput
                    label={t('guardian.phone')}
                    placeholder="(00) 00000-0000"
                    inputMode="tel"
                    withAsterisk
                    {...form.getInputProps('guardian.phone')}
                    onChange={(e) =>
                      form.setFieldValue('guardian.phone', formatPhone(e.currentTarget.value))
                    }
                  />
                </Grid.Col>
                <Grid.Col span={{ base: 12, sm: 4 }}>
                  <TextInput
                    label={t('guardian.email')}
                    type="email"
                    withAsterisk
                    {...form.getInputProps('guardian.email')}
                  />
                </Grid.Col>
              </Grid>
            </>
          )}

          <Divider label={t('auth.register.address')} labelPosition="left" />
          <AddressFields form={form} />

          <Divider label={t('auth.register.passwordSection')} labelPosition="left" />
          <Grid>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <PasswordInput
                label={t('fields.password')}
                description={t('auth.register.passwordHint', { count: MIN_PASSWORD_LENGTH })}
                // Hint under the field, so both password fields line up side by side.
                inputWrapperOrder={['label', 'input', 'description', 'error']}
                autoComplete="new-password"
                withAsterisk
                {...form.getInputProps('password')}
              />
            </Grid.Col>
            <Grid.Col span={{ base: 12, sm: 6 }}>
              <PasswordInput
                label={t('fields.passwordConfirm')}
                autoComplete="new-password"
                withAsterisk
                {...form.getInputProps('password_confirm')}
              />
            </Grid.Col>
          </Grid>

          <Checkbox
            mt="sm"
            label={
              <Trans
                i18nKey="legal.acceptLabel"
                components={{
                  terms: <Anchor href="/terms" target="_blank" rel="noreferrer" inherit />,
                  privacy: <Anchor href="/privacy" target="_blank" rel="noreferrer" inherit />,
                }}
              />
            }
            {...form.getInputProps('accept_terms', { type: 'checkbox' })}
          />
          {documentsError ? <Alert color="red">{t('errors.unexpected')}</Alert> : null}

          <Button
            type="submit"
            loading={form.submitting}
            disabled={!documents}
            fullWidth
            mt="sm"
          >
            {t('auth.register.submit')}
          </Button>
          <Anchor component={Link} to="/login" size="sm" ta="center">
            {t('auth.register.haveAccount')}
          </Anchor>
        </Stack>
      </form>
    </AuthCard>
  )
}
