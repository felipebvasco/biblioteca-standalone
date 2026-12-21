import {
  Alert,
  Button,
  Card,
  Group,
  Loader,
  NumberInput,
  SimpleGrid,
  Stack,
  Tabs,
  Text,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams, useSearchParams } from 'react-router'

import { ApiError } from '../api/client'
import { loansApi, type LoanSettings } from '../api/loans'
import { useAuth } from '../auth/useAuth'
import { BrandingSection } from '../components/BrandingSection'
import { LoanProfilesSection } from '../components/LoanProfilesSection'
import { OpeningHoursSection } from '../components/OpeningHoursSection'
import { useApiData } from '../hooks/useApiData'
import { MONEY_INPUT } from '../utils/money'

/** Each library's own loan rules, opening hours and look. Owners and managers. */
export function LibrarySettingsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const libraryId = Number(useParams().libraryId)
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'branding' ? 'branding' : 'rules'
  const role = user?.staff_roles.find((s) => s.library_id === libraryId)
  const libraryName = role?.branding?.name ?? role?.library_name
  return (
    <Stack py="md">
      <div>
        <Title order={2}>{t('settings.title')}</Title>
        <Text c="dimmed">{libraryName}</Text>
      </div>
      <Tabs
        value={tab}
        keepMounted={false}
        onChange={(value) => setParams(value === 'branding' ? { tab: 'branding' } : {})}
      >
        <Tabs.List>
          <Tabs.Tab value="rules">{t('settings.tabs.rules')}</Tabs.Tab>
          <Tabs.Tab value="branding">{t('settings.tabs.branding')}</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="rules" pt="md">
          <RulesTab libraryId={libraryId} />
        </Tabs.Panel>
        <Tabs.Panel value="branding" pt="md">
          <BrandingSection libraryId={libraryId} />
        </Tabs.Panel>
      </Tabs>
    </Stack>
  )
}

function RulesTab({ libraryId }: { libraryId: number }) {
  const { data } = useApiData(() => loansApi.settings(libraryId), String(libraryId))
  if (!data) return <Loader />
  const initial = { ...data, default_replacement_value: Number(data.default_replacement_value) }
  return <SettingsForm key={libraryId} libraryId={libraryId} initial={initial} />
}

type RuleField = Exclude<keyof LoanSettings, 'default_replacement_value' | 'fine_days'>

// Out-of-range values show "Entre X e Y" instead of being silently clamped (clampBehavior).
const FIELDS: { name: RuleField; min: number; max: number }[] = [
  { name: 'loan_days', min: 1, max: 90 },
  { name: 'renewals_allowed', min: 0, max: 10 },
  { name: 'max_active', min: 1, max: 50 },
  { name: 'pickup_days', min: 1, max: 7 },
  { name: 'max_reservations', min: 0, max: 10 },
]

function SettingsForm({ libraryId, initial }: { libraryId: number; initial: LoanSettings }) {
  const { t } = useTranslation()
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const form = useForm<LoanSettings>({
    initialValues: initial,
    validate: Object.fromEntries(
      [
        ...FIELDS,
        { name: 'default_replacement_value', min: 1, max: 10000 },
        { name: 'fine_days', min: 5, max: 120 },
      ].map(({ name, min, max }) => [
        name,
        (value: number | string) =>
          value === '' || Number(value) < min || Number(value) > max
            ? t('settings.range', { min, max })
            : null,
      ]),
    ),
  })

  async function submit(values: LoanSettings) {
    setSaving(true)
    setError(null)
    try {
      const saved = await loansApi.updateSettings(libraryId, values)
      const next = { ...saved, default_replacement_value: Number(saved.default_replacement_value) }
      form.setInitialValues(next)
      form.setValues(next)
      notifications.show({ color: 'green', message: t('settings.saved') })
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
      } else {
        setError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <Stack>
      <form onSubmit={form.onSubmit((values) => void submit(values))} noValidate>
        <Card>
          <Stack>
            <Title order={4}>{t('settings.loans')}</Title>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              {FIELDS.map(({ name, min, max }) => (
                <NumberInput
                  key={name}
                  label={t(`settings.${name}`)}
                  description={t(`settings.${name}Hint`)}
                  min={min}
                  max={max}
                  allowDecimal={false}
                  clampBehavior="none"
                  {...form.getInputProps(name)}
                />
              ))}
            </SimpleGrid>
            <Text size="sm" c="dimmed">
              {t('settings.weekendHint')}
            </Text>
            <Title order={4} mt="sm">
              {t('settings.fines')}
            </Title>
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <NumberInput
                label={t('settings.default_replacement_value')}
                description={t('settings.default_replacement_valueHint')}
                {...MONEY_INPUT}
                min={1}
                max={10000}
                clampBehavior="none"
                {...form.getInputProps('default_replacement_value')}
              />
              <NumberInput
                label={t('settings.fine_days')}
                description={t('settings.fine_daysHint')}
                min={5}
                max={120}
                allowDecimal={false}
                clampBehavior="none"
                {...form.getInputProps('fine_days')}
              />
            </SimpleGrid>
            <Text size="sm" c="dimmed">
              {t('settings.finesHint', { count: form.getInitialValues().fine_days })}
            </Text>
            {error && <Alert color="red">{error}</Alert>}
            <Group justify="flex-end">
              <Button type="submit" loading={saving} disabled={!form.isDirty()}>
                {t('catalog.save')}
              </Button>
            </Group>
          </Stack>
        </Card>
      </form>
      <OpeningHoursSection libraryId={libraryId} />
      <LoanProfilesSection libraryId={libraryId} general={form.getInitialValues()} />
    </Stack>
  )
}
