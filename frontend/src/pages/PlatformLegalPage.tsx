import {
  Alert,
  Badge,
  Button,
  Grid,
  Group,
  Loader,
  Modal,
  SegmentedControl,
  Stack,
  Table,
  Text,
  Textarea,
  TextInput,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ApiError } from '../api/client'
import {
  legalApi,
  type DocumentKind,
  type PlatformDocument,
  type PlatformDocumentInput,
} from '../api/legal'
import { Markdown } from '../components/Markdown'
import { useApiData } from '../hooks/useApiData'

type FormValues = Omit<PlatformDocumentInput, 'kind'>

function latestOf(docs: PlatformDocument[], kind: DocumentKind) {
  return docs.filter((d) => d.kind === kind).sort((a, b) => b.version - a.version)[0]
}

/** Platform admin: version history of the legal documents and publishing a new version. */
export function PlatformLegalPage() {
  const { t, i18n } = useTranslation()
  const { data, error, reload } = useApiData(legalApi.platformList)
  const [kind, setKind] = useState<DocumentKind>('terms')
  const [editing, setEditing] = useState(false)

  const form = useForm<FormValues>({
    initialValues: {
      title_pt: '',
      title_en: '',
      content_pt: '',
      content_en: '',
      changes_pt: '',
      changes_en: '',
    },
    validate: {
      title_pt: (v) => (v.trim() ? null : t('validation.required')),
      title_en: (v) => (v.trim() ? null : t('validation.required')),
      content_pt: (v) => (v.trim() ? null : t('validation.required')),
      content_en: (v) => (v.trim() ? null : t('validation.required')),
    },
  })

  function openPublish() {
    // Start from the current text, so the admin edits only what changes.
    const latest = data ? latestOf(data, kind) : undefined
    form.setValues({
      title_pt: latest?.title_pt ?? '',
      title_en: latest?.title_en ?? '',
      content_pt: latest?.content_pt ?? '',
      content_en: latest?.content_en ?? '',
      changes_pt: '',
      changes_en: '',
    })
    form.clearErrors()
    setEditing(true)
  }

  async function handlePublish(values: FormValues) {
    try {
      const doc = await legalApi.publish({ kind, ...values })
      notifications.show({
        color: 'green',
        message: t('platformLegal.published', { version: doc.version }),
      })
      setEditing(false)
      reload()
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
      } else {
        notifications.show({
          color: 'red',
          message: err instanceof ApiError ? err.message : t('errors.unexpected'),
        })
      }
    }
  }

  const versions = (data ?? []).filter((d) => d.kind === kind)
  const latest = data ? latestOf(data, kind) : undefined

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t('platformLegal.title')}</Title>
        <Button onClick={openPublish} disabled={!data}>
          {t('platformLegal.publish')}
        </Button>
      </Group>
      <Text c="dimmed" size="sm">
        {t('platformLegal.hint')}
      </Text>
      <SegmentedControl
        value={kind}
        onChange={(value) => setKind(value as DocumentKind)}
        data={[
          { value: 'terms', label: t('legal.terms') },
          { value: 'privacy', label: t('legal.privacy') },
        ]}
        w="fit-content"
      />

      {error ? (
        <Alert color="red">{t('errors.unexpected')}</Alert>
      ) : !data ? (
        <Loader />
      ) : (
        <Table striped>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t('platformLegal.version')}</Table.Th>
              <Table.Th>{t('platformLegal.publishedAt')}</Table.Th>
              <Table.Th>{t('platformLegal.publishedBy')}</Table.Th>
              <Table.Th>{t('platformLegal.changes')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {versions.map((doc) => (
              <Table.Tr key={doc.id}>
                <Table.Td>
                  <Group gap="xs">
                    v{doc.version}
                    {doc.id === latest?.id && (
                      <Badge color="green" size="sm">
                        {t('platformLegal.current')}
                      </Badge>
                    )}
                  </Group>
                </Table.Td>
                <Table.Td>
                  {new Date(doc.published_at).toLocaleString(i18n.resolvedLanguage)}
                </Table.Td>
                <Table.Td>{doc.published_by_name || '—'}</Table.Td>
                <Table.Td>
                  <Markdown>
                    {(i18n.resolvedLanguage === 'en' ? doc.changes_en : doc.changes_pt) ||
                      t('platformLegal.firstVersion')}
                  </Markdown>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}

      <Modal
        opened={editing}
        onClose={() => setEditing(false)}
        title={t('platformLegal.publishTitle', {
          title: t(kind === 'terms' ? 'legal.terms' : 'legal.privacy'),
          version: (latest?.version ?? 0) + 1,
        })}
        size="xl"
      >
        <form onSubmit={form.onSubmit(handlePublish)} noValidate>
          <Stack>
            <Alert color="yellow">{t('platformLegal.warning')}</Alert>
            <Grid>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <TextInput
                  label={t('platformLegal.titlePt')}
                  withAsterisk
                  {...form.getInputProps('title_pt')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <TextInput
                  label={t('platformLegal.titleEn')}
                  withAsterisk
                  {...form.getInputProps('title_en')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('platformLegal.changesPt')}
                  description={t('platformLegal.changesHint')}
                  rows={3}
                  resize="vertical"
                  withAsterisk={Boolean(latest)}
                  {...form.getInputProps('changes_pt')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('platformLegal.changesEn')}
                  description={t('platformLegal.changesHint')}
                  rows={3}
                  resize="vertical"
                  withAsterisk={Boolean(latest)}
                  {...form.getInputProps('changes_en')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('platformLegal.contentPt')}
                  description={t('platformLegal.markdownHint')}
                  rows={14}
                  resize="vertical"
                  withAsterisk
                  {...form.getInputProps('content_pt')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('platformLegal.contentEn')}
                  description={t('platformLegal.markdownHint')}
                  rows={14}
                  resize="vertical"
                  withAsterisk
                  {...form.getInputProps('content_en')}
                />
              </Grid.Col>
            </Grid>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setEditing(false)}>
                {t('common.cancel')}
              </Button>
              <Button type="submit" loading={form.submitting}>
                {t('platformLegal.confirmPublish')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Stack>
  )
}
