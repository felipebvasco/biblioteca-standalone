import { Card, List, SegmentedControl, Stack, Switch, Text, Title } from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { authApi, type EmailLanguage, type Preferences } from '../api/auth'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/useAuth'
import { appLanguage, emailLanguage } from '../utils/language'

/** The language of the app and of the person's emails, and whether reminders are wanted. */
export function PreferencesPage() {
  const { t, i18n } = useTranslation()
  const { user, refresh } = useAuth()
  const [busy, setBusy] = useState(false)
  if (!user) return null
  const language = emailLanguage(i18n.resolvedLanguage)

  async function save(data: Preferences) {
    setBusy(true)
    try {
      await authApi.updatePreferences(data)
      await refresh()
      // i18n.t, not t: t is bound to the language of the last render, before a switch.
      notifications.show({ color: 'green', message: i18n.t('preferences.saved') })
    } catch (err) {
      notifications.show({
        color: 'red',
        message: err instanceof ApiError ? err.message : t('errors.unexpected'),
      })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Stack py="md" maw={640}>
      <Title order={2}>{t('preferences.title')}</Title>
      <Card>
        <Stack gap="xs">
          <Title order={4}>{t('preferences.language')}</Title>
          <Text size="sm" c="dimmed">
            {t('preferences.languageHint')}
          </Text>
          <SegmentedControl
            value={language}
            disabled={busy}
            onChange={(value) => {
              void i18n.changeLanguage(appLanguage(value as EmailLanguage))
              void save({ language: value as EmailLanguage })
            }}
            data={[
              { value: 'pt-br', label: 'Português' },
              { value: 'en', label: 'English' },
            ]}
            aria-label={t('preferences.language')}
            style={{ alignSelf: 'flex-start' }}
          />
        </Stack>
      </Card>
      <Card>
        <Stack gap="sm">
          <Title order={4}>{t('preferences.emails')}</Title>
          <Switch
            label={t('preferences.reminders')}
            description={t('preferences.remindersHint')}
            checked={user.email_reminders}
            disabled={busy}
            onChange={(e) => void save({ email_reminders: e.currentTarget.checked })}
          />
          <div>
            <Text size="sm" fw={700}>
              {t('preferences.alwaysSent')}
            </Text>
            <List size="sm" c="dimmed">
              <List.Item>{t('preferences.alwaysLine')}</List.Item>
              <List.Item>{t('preferences.alwaysFines')}</List.Item>
              <List.Item>{t('preferences.alwaysAccount')}</List.Item>
            </List>
          </div>
          {user.is_minor && (
            <Text size="sm" c="dimmed">
              {t('preferences.guardianHint')}
            </Text>
          )}
        </Stack>
      </Card>
    </Stack>
  )
}
