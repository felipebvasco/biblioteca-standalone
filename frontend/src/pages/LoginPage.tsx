import { Alert, Anchor, Button, Checkbox, Group, Stack, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { AuthCard } from '../components/AuthCard'
import { PasswordInput } from '../components/PasswordInput'
import { useAuth } from '../auth/useAuth'
import { formatCpf, isValidCpf, onlyDigits } from '../utils/br'
import { fullDate } from '../utils/dates'
import { DELETION_DATE_KEY } from '../utils/deletion'

interface LoginValues {
  cpf: string
  password: string
  rememberMe: boolean
}

export function LoginPage() {
  const { t, i18n } = useTranslation()
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  // The server's message comes in the language of the attempt: hidden after switching language.
  const [failure, setFailure] = useState<{
    code?: string
    message: string
    language?: string
  } | null>(null)
  const error = failure?.language === i18n.resolvedLanguage ? failure : null
  // Just deleted the account: say until when logging in again cancels it.
  const [deletionDate] = useState(() => sessionStorage.getItem(DELETION_DATE_KEY))
  useEffect(() => sessionStorage.removeItem(DELETION_DATE_KEY), [])

  const form = useForm<LoginValues>({
    initialValues: { cpf: '', password: '', rememberMe: false },
    validate: {
      cpf: (value) => (isValidCpf(value) ? null : t('validation.cpf')),
      password: (value) => (value ? null : t('validation.required')),
    },
  })

  async function handleSubmit(values: LoginValues) {
    setFailure(null)
    try {
      const user = await login(onlyDigits(values.cpf), values.password, values.rememberMe)
      if (user.deletion_cancelled) {
        notifications.show({ color: 'green', autoClose: 10000, message: t('profile.welcomeBack') })
      }
      const from = (location.state as { from?: string } | null)?.from
      await navigate(from ?? '/', { replace: true })
    } catch (err) {
      if (err instanceof ApiError) {
        setFailure({ code: err.code, message: err.message, language: i18n.resolvedLanguage })
      } else {
        setFailure({ message: t('errors.unexpected'), language: i18n.resolvedLanguage })
      }
    }
  }

  return (
    <AuthCard title={t('auth.login.title')} subtitle={t('auth.login.subtitle')}>
      <form onSubmit={form.onSubmit(handleSubmit)} noValidate>
        <Stack>
          {deletionDate && !error && (
            <Alert color="yellow">
              {t('profile.deletionScheduled', { date: fullDate(deletionDate, i18n.language) })}
            </Alert>
          )}
          {error && (
            <Alert color={error.code === 'email_not_verified' ? 'yellow' : 'red'}>
              {error.message}
              {error.code === 'email_not_verified' && (
                <>
                  {' '}
                  <Anchor component={Link} to="/resend-verification" size="sm">
                    {t('auth.login.resendLink')}
                  </Anchor>
                </>
              )}
            </Alert>
          )}
          <TextInput
            label={t('fields.cpf')}
            placeholder="000.000.000-00"
            inputMode="numeric"
            autoComplete="username"
            {...form.getInputProps('cpf')}
            onChange={(e) => form.setFieldValue('cpf', formatCpf(e.currentTarget.value))}
          />
          <PasswordInput
            label={t('fields.password')}
            autoComplete="current-password"
            {...form.getInputProps('password')}
          />
          <Group justify="space-between">
            <Checkbox
              label={t('auth.login.rememberMe')}
              {...form.getInputProps('rememberMe', { type: 'checkbox' })}
            />
            <Anchor component={Link} to="/forgot-password" size="sm">
              {t('auth.login.forgotPassword')}
            </Anchor>
          </Group>
          <Button type="submit" loading={form.submitting} fullWidth>
            {t('auth.login.submit')}
          </Button>
          <Anchor component={Link} to="/register" size="sm" ta="center">
            {t('auth.login.noAccount')}
          </Anchor>
        </Stack>
      </form>
    </AuthCard>
  )
}
