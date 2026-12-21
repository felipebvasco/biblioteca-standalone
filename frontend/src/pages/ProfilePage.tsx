import {
  Alert,
  Button,
  Card,
  Checkbox,
  Grid,
  Group,
  List,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import {
  authApi,
  type ContactData,
  type DeletionBlocker,
  type User,
} from '../api/auth'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/useAuth'
import { AddressFields } from '../components/AddressFields'
import { PasswordInput } from '../components/PasswordInput'
import { useApiData } from '../hooks/useApiData'
import { formatCep, formatCpf, formatPhone, onlyDigits } from '../utils/br'
import { fullDate } from '../utils/dates'
import { DELETION_DATE_KEY } from '../utils/deletion'
import { brl } from '../utils/money'

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback
}

/**
 * Meu perfil: personal data (read-only), contact data, a copy of one's data and account
 * deletion (LGPD, Art. 18).
 */
export function ProfilePage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  if (!user) return null
  return (
    <Stack py="md" maw={760}>
      <Title order={2}>{t('profile.title')}</Title>
      <PersonalData user={user} />
      <ContactSection user={user} />
      <ExportSection />
      <DeletionSection />
    </Stack>
  )
}

function PersonalData({ user }: { user: User }) {
  const { t, i18n } = useTranslation()
  const items = [
    [t('fields.fullName'), user.full_name],
    [t('fields.cpf'), formatCpf(user.cpf)],
    ...(user.birth_date
      ? [[t('fields.birthDate'), fullDate(user.birth_date, i18n.language)]]
      : []),
  ]
  return (
    <Card>
      <Stack gap="sm">
        <Title order={4}>{t('profile.personal')}</Title>
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          {items.map(([label, value]) => (
            <div key={label}>
              <Text size="xs" c="dimmed">
                {label}
              </Text>
              <Text fw={600}>{value}</Text>
            </div>
          ))}
        </SimpleGrid>
        <Text size="sm" c="dimmed">
          {t('profile.personalHint')}
        </Text>
      </Stack>
    </Card>
  )
}

function contactValues(user: User): ContactData {
  return {
    phone: user.phone ? formatPhone(user.phone) : '',
    cep: user.cep ? formatCep(user.cep) : '',
    street: user.street,
    number: user.number,
    complement: user.complement,
    neighborhood: user.neighborhood,
    city: user.city,
    state: user.state,
  }
}

function ContactSection({ user }: { user: User }) {
  const { t } = useTranslation()
  const { refresh } = useAuth()
  const [saving, setSaving] = useState(false)
  // Members need a complete address (as at sign-up); staff-only accounts may leave it blank.
  const required = Boolean(user.birth_date)
  const need = (value: string) => (!required || value.trim() ? null : t('validation.required'))

  const form = useForm<ContactData>({
    initialValues: contactValues(user),
    validate: {
      phone: (value) =>
        (!required && !value) || onlyDigits(value).length >= 10 ? null : t('validation.phone'),
      cep: (value) =>
        (!required && !value) || onlyDigits(value).length === 8 ? null : t('validation.cep'),
      street: need,
      number: need,
      neighborhood: need,
      city: need,
      state: need,
    },
  })

  async function save(values: ContactData) {
    setSaving(true)
    try {
      const saved = await authApi.updateContact({
        ...values,
        phone: onlyDigits(values.phone),
        cep: onlyDigits(values.cep),
      })
      form.resetDirty(contactValues(saved))
      await refresh()
      notifications.show({ color: 'green', message: t('profile.saved') })
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
      } else {
        notifications.show({ color: 'red', message: errorMessage(err, t('errors.unexpected')) })
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <Card>
      <Stack gap="md">
        <Title order={4}>{t('profile.contact')}</Title>
        <EmailField user={user} />
        <form onSubmit={form.onSubmit(save)} noValidate>
          <Stack gap="md">
            <Grid>
              <Grid.Col span={{ base: 12, sm: 6 }}>
                <TextInput
                  label={t('fields.phone')}
                  placeholder="(00) 00000-0000"
                  inputMode="tel"
                  autoComplete="tel"
                  withAsterisk={required}
                  {...form.getInputProps('phone')}
                  onChange={(e) => form.setFieldValue('phone', formatPhone(e.currentTarget.value))}
                />
              </Grid.Col>
            </Grid>
            <AddressFields form={form} />
            <Text size="sm" c="dimmed">
              {t('profile.contactHint')}
            </Text>
            <Group>
              <Button type="submit" loading={saving} disabled={!form.isDirty()}>
                {t('profile.save')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Stack>
    </Card>
  )
}

function EmailField({ user }: { user: User }) {
  const { t } = useTranslation()
  const { refresh } = useAuth()
  const [editing, setEditing] = useState(false)
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function send(address: string) {
    setBusy(true)
    setError(null)
    try {
      await authApi.requestEmailChange(address)
      await refresh()
      setEditing(false)
      setEmail('')
      notifications.show({ color: 'green', message: t('profile.emailSent', { email: address }) })
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (err.fieldErrors.email ?? err.message)
          : t('errors.unexpected'),
      )
    } finally {
      setBusy(false)
    }
  }

  async function cancel() {
    setBusy(true)
    try {
      await authApi.cancelEmailChange()
      await refresh()
    } catch (err) {
      notifications.show({ color: 'red', message: errorMessage(err, t('errors.unexpected')) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Stack gap="xs">
      <Group align="flex-end" wrap="wrap">
        <TextInput
          label={t('fields.email')}
          value={user.email}
          readOnly
          style={{ flex: '1 1 16rem' }}
        />
        {!editing && (
          <Button variant="default" onClick={() => setEditing(true)}>
            {t('profile.changeEmail')}
          </Button>
        )}
      </Group>
      {editing && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (!/^\S+@\S+\.\S+$/.test(email.trim())) {
              setError(t('validation.email'))
              return
            }
            void send(email.trim())
          }}
          noValidate
        >
          <Group align="flex-start" wrap="wrap">
            <TextInput
              label={t('profile.newEmail')}
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.currentTarget.value)}
              error={error}
              style={{ flex: '1 1 16rem' }}
              data-autofocus
            />
            <Group mt={25}>
              <Button type="submit" loading={busy}>
                {t('profile.sendLink')}
              </Button>
              <Button
                variant="subtle"
                onClick={() => {
                  setEditing(false)
                  setError(null)
                }}
              >
                {t('common.cancel')}
              </Button>
            </Group>
          </Group>
        </form>
      )}
      {user.pending_email && (
        <Alert color="yellow">
          <Stack gap="xs">
            <Text size="sm">
              <Trans
                i18nKey="profile.emailPending"
                values={{ email: user.pending_email }}
                components={{ b: <b /> }}
              />
            </Text>
            <Group gap="xs">
              <Button
                size="xs"
                variant="light"
                loading={busy}
                onClick={() => void send(user.pending_email)}
              >
                {t('profile.resendLink')}
              </Button>
              <Button size="xs" variant="subtle" disabled={busy} onClick={() => void cancel()}>
                {t('profile.cancelEmailChange')}
              </Button>
            </Group>
          </Stack>
        </Alert>
      )}
    </Stack>
  )
}

function ExportSection() {
  const { t } = useTranslation()
  return (
    <Card>
      <Stack gap="sm">
        <Title order={4}>{t('profile.export')}</Title>
        <Text size="sm">{t('profile.exportText')}</Text>
        <Group>
          <Button component="a" href={authApi.exportUrl('pdf')} download>
            {t('profile.exportPdf')}
          </Button>
          <Button component="a" variant="default" href={authApi.exportUrl('json')} download>
            {t('profile.exportJson')}
          </Button>
        </Group>
        <Text size="xs" c="dimmed">
          {t('profile.exportHint')}
        </Text>
      </Stack>
    </Card>
  )
}

function blockerText(blocker: DeletionBlocker, t: ReturnType<typeof useTranslation>['t'], language: string) {
  const values = { library: blocker.library, count: blocker.count }
  switch (blocker.code) {
    case 'open_loan':
      return t('profile.blockers.openLoan', values)
    case 'unpaid_fine':
      return t('profile.blockers.unpaidFine', {
        ...values,
        amount: brl(blocker.amount ?? '0', language),
      })
    case 'staff_role':
      return t('profile.blockers.staffRole', {
        ...values,
        role: t(`roles.${blocker.role ?? 'worker'}`),
      })
    case 'platform_admin':
      return t('profile.blockers.platformAdmin')
  }
}

function DeletionSection() {
  const { t, i18n } = useTranslation()
  const { forget } = useAuth()
  const navigate = useNavigate()
  const { data } = useApiData(authApi.deletionCheck, 'deletion-check', { refreshOnFocus: true })
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [agree, setAgree] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const days = data?.grace_days ?? 30
  const blockers = data?.blockers ?? []

  function close() {
    setOpen(false)
    setPassword('')
    setAgree(false)
    setError(null)
  }

  async function confirm() {
    setBusy(true)
    setError(null)
    try {
      const { deletion_date } = await authApi.deleteAccount(password)
      sessionStorage.setItem(DELETION_DATE_KEY, deletion_date)
      // The server already logged the person out everywhere.
      forget()
      await navigate('/login', { replace: true })
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (err.fieldErrors.password ?? err.message)
          : t('errors.unexpected'),
      )
      setBusy(false)
    }
  }

  return (
    <Card style={{ borderColor: 'var(--mantine-color-red-filled)' }}>
      <Stack gap="sm">
        <Title order={4} c="red">
          {t('profile.delete')}
        </Title>
        {data && blockers.length > 0 ? (
          <Alert color="yellow" title={t('profile.blockersTitle')}>
            <List size="sm" spacing={4}>
              {blockers.map((blocker) => (
                <List.Item key={`${blocker.code}-${blocker.library}-${blocker.role ?? ''}`}>
                  {blockerText(blocker, t, i18n.language)}
                </List.Item>
              ))}
            </List>
          </Alert>
        ) : (
          <>
            <Text size="sm">
              <Trans i18nKey="profile.deleteText" values={{ count: days }} components={{ b: <b /> }} />
            </Text>
            <Text size="sm" c="dimmed">
              {t('profile.deleteKept')}
            </Text>
          </>
        )}
        <Group>
          <Button
            color="red"
            variant="outline"
            disabled={!data || blockers.length > 0}
            onClick={() => setOpen(true)}
          >
            {t('profile.delete')}
          </Button>
        </Group>
      </Stack>
      <Modal opened={open} onClose={close} title={t('profile.deleteConfirmTitle')} centered>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void confirm()
          }}
        >
          <Stack>
            <Text size="sm">
              <Trans i18nKey="profile.deleteText" values={{ count: days }} components={{ b: <b /> }} />
            </Text>
            <Text size="sm" c="dimmed">
              {t('profile.deleteKept')}
            </Text>
            <PasswordInput
              label={t('profile.deletePassword')}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              error={error}
              data-autofocus
            />
            <Checkbox
              label={t('profile.deleteAgree', { count: days })}
              checked={agree}
              onChange={(e) => setAgree(e.currentTarget.checked)}
            />
            <Group justify="flex-end">
              <Button variant="default" onClick={close}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" color="red" loading={busy} disabled={!agree || !password}>
                {t('profile.delete')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Card>
  )
}
