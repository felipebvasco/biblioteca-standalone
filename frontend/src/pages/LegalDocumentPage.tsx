import { Alert, Loader, Paper, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { legalApi, type DocumentKind } from '../api/legal'
import { Markdown } from '../components/Markdown'
import { useApiData } from '../hooks/useApiData'

/** Public page with the current Terms of Use or Privacy Policy. */
export function LegalDocumentPage({ kind }: { kind: DocumentKind }) {
  const { t, i18n } = useTranslation()
  const { data, error } = useApiData(
    () => legalApi.document(kind),
    `${kind}:${i18n.resolvedLanguage}`,
  )

  if (error) return <Alert color="red">{t('errors.unexpected')}</Alert>
  if (!data) return <Loader />

  return (
    <Paper withBorder p="xl" radius="md" my="md">
      <Stack gap="xs">
        <Title order={1}>{data.title}</Title>
        <Text c="dimmed" size="sm">
          {t('legal.versionOf', {
            version: data.version,
            date: new Date(data.published_at).toLocaleDateString(i18n.resolvedLanguage),
          })}
        </Text>
        <Markdown>{data.content}</Markdown>
      </Stack>
    </Paper>
  )
}
