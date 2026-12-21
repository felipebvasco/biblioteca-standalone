import { Alert, Anchor, Button, Stack, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { ApiError } from '../api/client'

interface EmailRequestFormProps {
  submitLabel: string
  onSubmit: (email: string) => Promise<{ detail: string }>
}

/** Single email field used by "forgot password" and "resend confirmation". */
export function EmailRequestForm({ submitLabel, onSubmit }: EmailRequestFormProps) {
  const { t } = useTranslation()
  const [result, setResult] = useState<{ ok: boolean; message: string } | null>(null)
  const form = useForm({
    initialValues: { email: '' },
    validate: {
      email: (value: string) => (/^\S+@\S+\.\S+$/.test(value) ? null : t('validation.email')),
    },
  })

  async function handleSubmit({ email }: { email: string }) {
    try {
      const response = await onSubmit(email.trim())
      setResult({ ok: true, message: response.detail })
    } catch (err) {
      setResult({
        ok: false,
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    }
  }

  return (
    <form onSubmit={form.onSubmit(handleSubmit)} noValidate>
      <Stack>
        {result && <Alert color={result.ok ? 'green' : 'red'}>{result.message}</Alert>}
        <TextInput
          label={t('fields.email')}
          type="email"
          autoComplete="email"
          {...form.getInputProps('email')}
        />
        <Button type="submit" loading={form.submitting} fullWidth>
          {submitLabel}
        </Button>
        <Anchor component={Link} to="/login" size="sm" ta="center">
          {t('auth.backToLogin')}
        </Anchor>
      </Stack>
    </form>
  )
}
