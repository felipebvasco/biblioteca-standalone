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
  type OwnerDocument,
  type OwnerDocumentInput,
} from '../api/legal'
import { Markdown } from '../components/Markdown'
import { useApiData } from '../hooks/useApiData'

type FormValues = Omit<OwnerDocumentInput, 'kind'>

function latestOf(docs: OwnerDocument[], kind: DocumentKind) {
  return docs.filter((d) => d.kind === kind).sort((a, b) => b.version - a.version)[0]
}

/** Owners: version history of the legal documents and publishing a new version. */
export function LegalDocumentsPage() {
  const { t, i18n } = useTranslation()
  const { data, error, reload } = useApiData(legalApi.ownerList)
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
        message: t('legalAdmin.published', { version: doc.version }),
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
        <Title order={2}>{t('legalAdmin.title')}</Title>
        <Button onClick={openPublish} disabled={!data}>
          {t('legalAdmin.publish')}
        </Button>
      </Group>
      <Text c="dimmed" size="sm">
        {t('legalAdmin.hint')}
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
              <Table.Th>{t('legalAdmin.version')}</Table.Th>
              <Table.Th>{t('legalAdmin.publishedAt')}</Table.Th>
              <Table.Th>{t('legalAdmin.publishedBy')}</Table.Th>
              <Table.Th>{t('legalAdmin.changes')}</Table.Th>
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
                        {t('legalAdmin.current')}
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
                      t('legalAdmin.firstVersion')}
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
        title={t('legalAdmin.publishTitle', {
          title: t(kind === 'terms' ? 'legal.terms' : 'legal.privacy'),
          version: (latest?.version ?? 0) + 1,
        })}
        size="xl"
      >
        <form onSubmit={form.onSubmit(handlePublish)} noValidate>
          <Stack>
            <Alert color="yellow">{t('legalAdmin.warning')}</Alert>
            <Grid>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <TextInput
                  label={t('legalAdmin.titlePt')}
                  withAsterisk
                  {...form.getInputProps('title_pt')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <TextInput
                  label={t('legalAdmin.titleEn')}
                  withAsterisk
                  {...form.getInputProps('title_en')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('legalAdmin.changesPt')}
                  description={t('legalAdmin.changesHint')}
                  rows={3}
                  resize="vertical"
                  withAsterisk={Boolean(latest)}
                  {...form.getInputProps('changes_pt')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('legalAdmin.changesEn')}
                  description={t('legalAdmin.changesHint')}
                  rows={3}
                  resize="vertical"
                  withAsterisk={Boolean(latest)}
                  {...form.getInputProps('changes_en')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('legalAdmin.contentPt')}
                  description={t('legalAdmin.markdownHint')}
                  rows={14}
                  resize="vertical"
                  withAsterisk
                  {...form.getInputProps('content_pt')}
                />
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 6 }}>
                <Textarea
                  label={t('legalAdmin.contentEn')}
                  description={t('legalAdmin.markdownHint')}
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
                {t('legalAdmin.confirmPublish')}
              </Button>
            </Group>
          </Stack>
        </form>
      </Modal>
    </Stack>
  )
}
