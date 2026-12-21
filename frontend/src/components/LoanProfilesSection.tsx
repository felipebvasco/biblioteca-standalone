import {
  Alert,
  Badge,
  Button,
  Card,
  Grid,
  Group,
  Modal,
  NumberInput,
  SegmentedControl,
  Stack,
  Switch,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import { loansApi, type LoanProfile, type LoanProfileInput, type LoanSettings } from '../api/loans'
import { useApiData } from '../hooks/useApiData'
import {
  RULE_KEYS,
  RULE_LIMITS,
  profileSummary,
  ruleValue,
  type RuleKey,
} from '../utils/loanRules'

type General = Pick<LoanSettings, 'loan_days' | 'renewals_allowed' | 'fine_days'>

const EMPTY: LoanProfileInput = {
  name: '',
  local_only: false,
  loan_days: null,
  renewals_allowed: null,
  fine_days: null,
}

/** Named rules (Lançamento, Obra rara...) that books and magazine titles can use. */
export function LoanProfilesSection({ libraryId, general }: { libraryId: number; general: General }) {
  const { t } = useTranslation()
  const { data: profiles, reload } = useApiData(
    () => loansApi.profiles(libraryId),
    `profiles-${libraryId}`,
  )
  // The profile being edited: an id, 'new', or none.
  const [selected, setSelected] = useState<number | 'new' | null>(null)
  const current =
    selected === 'new' ? null : (profiles?.find((profile) => profile.id === selected) ?? null)
  const editing = selected === 'new' || current !== null

  return (
    <Card>
      <Grid gap="xl">
        <Grid.Col span={{ base: 12, md: editing ? 5 : 12 }}>
          <Stack gap="sm">
            <Group justify="space-between">
              <Title order={4}>{t('rules.profiles')}</Title>
              <Button size="xs" onClick={() => setSelected('new')}>
                {t('rules.newProfile')}
              </Button>
            </Group>
            <Text size="sm" c="dimmed">
              {t('rules.profilesHint')}
            </Text>
            {profiles?.length === 0 && (
              <Text size="sm" c="dimmed">
                {t('rules.noProfiles')}
              </Text>
            )}
            {profiles?.map((profile) => (
              <UnstyledButton
                key={profile.id}
                onClick={() => setSelected(profile.id)}
                aria-pressed={profile.id === selected}
                p="sm"
                style={{
                  borderRadius: 'var(--mantine-radius-md)',
                  border: `1px solid ${
                    profile.id === selected
                      ? 'var(--mantine-primary-color-filled)'
                      : 'var(--mantine-color-default-border)'
                  }`,
                }}
              >
                <Group justify="space-between" wrap="nowrap">
                  <div>
                    <Text fw={700}>{profile.name}</Text>
                    <Text size="sm" c="dimmed">
                      {profileSummary(profile, general, t)}
                    </Text>
                  </div>
                  <Badge variant="light" style={{ flexShrink: 0 }}>
                    {t('rules.items', { count: profile.items })}
                  </Badge>
                </Group>
              </UnstyledButton>
            ))}
          </Stack>
        </Grid.Col>
        {editing && (
          <Grid.Col span={{ base: 12, md: 7 }}>
            <ProfileEditor
              key={selected}
              libraryId={libraryId}
              general={general}
              profile={current}
              onSaved={(saved) => {
                reload()
                setSelected(saved?.id ?? null)
              }}
              onClose={() => setSelected(null)}
            />
          </Grid.Col>
        )}
      </Grid>
    </Card>
  )
}

function ProfileEditor({
  libraryId,
  general,
  profile,
  onSaved,
  onClose,
}: {
  libraryId: number
  general: General
  profile: LoanProfile | null
  onSaved: (profile: LoanProfile | null) => void
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [values, setValues] = useState<LoanProfileInput>(
    profile
      ? {
          name: profile.name,
          local_only: profile.local_only,
          loan_days: profile.loan_days,
          renewals_allowed: profile.renewals_allowed,
          fine_days: profile.fine_days,
        }
      : EMPTY,
  )
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const set = (patch: Partial<LoanProfileInput>) => setValues((old) => ({ ...old, ...patch }))
  const becomesLocal = values.local_only && !profile?.local_only && (profile?.items ?? 0) > 0

  async function save() {
    setBusy(true)
    setErrors({})
    try {
      const saved = profile
        ? await loansApi.updateProfile(libraryId, profile.id, values)
        : await loansApi.createProfile(libraryId, values)
      notifications.show({ color: 'green', message: t('rules.saved', { name: saved.name }) })
      onSaved(saved)
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        setErrors(err.fieldErrors)
      } else {
        notifications.show({
          color: 'red',
          message: err instanceof ApiError ? err.message : t('errors.unexpected'),
        })
      }
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!profile) return
    setBusy(true)
    try {
      await loansApi.deleteProfile(libraryId, profile.id)
      notifications.show({ color: 'green', message: t('rules.deleted', { name: profile.name }) })
      onSaved(null)
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
      setBusy(false)
    }
  }

  return (
    <Stack gap="md">
      <Text size="xs" c="dimmed" fw={700} tt="uppercase">
        {profile ? t('rules.editing') : t('rules.creating')}
      </Text>
      <TextInput
        label={t('rules.name')}
        placeholder={t('rules.namePlaceholder')}
        value={values.name}
        onChange={(e) => set({ name: e.currentTarget.value })}
        error={errors.name}
        withAsterisk
        data-autofocus
      />
      <Card withBorder p="sm">
        <Switch
          label={t('rules.localOnly')}
          description={t('rules.localOnlyHint')}
          checked={values.local_only}
          onChange={(e) => set({ local_only: e.currentTarget.checked })}
        />
      </Card>
      {becomesLocal && (
        <Alert color="yellow">{t('rules.localOnlyWarning', { count: profile?.items ?? 0 })}</Alert>
      )}
      {!values.local_only &&
        RULE_KEYS.map((key) => (
          <RuleField
            key={key}
            name={key}
            value={values[key]}
            general={general[key]}
            error={errors[key]}
            onChange={(value) => set({ [key]: value })}
          />
        ))}
      <Text size="sm" c="dimmed">
        {t('rules.editorHint')}
      </Text>
      <Group justify="space-between">
        <Group gap="xs">
          <Button loading={busy} onClick={() => void save()} disabled={!values.name.trim()}>
            {t('rules.save')}
          </Button>
          <Button variant="default" onClick={onClose}>
            {t('common.cancel')}
          </Button>
        </Group>
        {profile && (
          <Button color="red" variant="outline" onClick={() => setConfirmDelete(true)}>
            {t('rules.delete')}
          </Button>
        )}
      </Group>
      <Modal
        opened={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title={t('rules.deleteTitle', { name: profile?.name ?? '' })}
        centered
      >
        <Stack>
          <Text>
            {profile && profile.items > 0
              ? t('rules.deleteText', { count: profile.items })
              : t('rules.deleteUnused')}
          </Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirmDelete(false)}>
              {t('common.cancel')}
            </Button>
            <Button color="red" loading={busy} onClick={() => void remove()}>
              {t('rules.delete')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Stack>
  )
}

/** One rule: "same as the general rule (7 days)" or a custom value. */
function RuleField({
  name,
  value,
  general,
  error,
  onChange,
}: {
  name: RuleKey
  value: number | null
  general: number
  error?: string
  onChange: (value: number | null) => void
}) {
  const { t } = useTranslation()
  const [min, max] = RULE_LIMITS[name]
  const custom = value !== null
  // What is typed, which may be empty for a moment while it is replaced.
  const [text, setText] = useState<number | string>(value ?? general)
  return (
    <Stack gap={6}>
      <Text fw={700} size="sm">
        {t(`rules.field.${name}`)}
      </Text>
      <Group gap="sm" align="center">
        <SegmentedControl
          size="xs"
          value={custom ? 'custom' : 'general'}
          onChange={(choice) => {
            setText(general)
            onChange(choice === 'custom' ? general : null)
          }}
          data={[
            {
              value: 'general',
              label: t('rules.sameAs', { value: ruleValue(name, general, t) }),
            },
            { value: 'custom', label: t('rules.custom') },
          ]}
          aria-label={t(`rules.field.${name}`)}
        />
        {custom && (
          <NumberInput
            w={120}
            size="xs"
            min={min}
            max={max}
            allowDecimal={false}
            value={text}
            onChange={(next) => {
              setText(next)
              if (typeof next === 'number') onChange(next)
            }}
            onBlur={() => setText(value ?? general)}
            aria-label={t(`rules.field.${name}`)}
            error={error}
          />
        )}
      </Group>
      <Text size="xs" c="dimmed">
        {t(`rules.fieldHint.${name}`)}
      </Text>
    </Stack>
  )
}
