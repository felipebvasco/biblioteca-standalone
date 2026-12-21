import {
  Alert,
  Anchor,
  Button,
  Card,
  Group,
  Loader,
  MultiSelect,
  NumberInput,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Textarea,
  Title,
} from '@mantine/core'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { MONEY_INPUT } from '../utils/money'
import { AGE_RATINGS, catalogApi, magazinesApi, type AgeRating, type Magazine } from '../api/catalog'
import { useAuth } from '../auth/useAuth'
import { ArrowLeftIcon } from '../components/icons'
import { NewGenreModal } from '../components/NewGenreModal'
import { RuleProfilePicker } from '../components/RuleProfilePicker'
import { useApiData } from '../hooks/useApiData'

interface FormValues {
  issn: string
  title: string
  publisher: string
  language: string
  description: string
  age_rating: string
  genres: string[]
  shelf_location: string
  classification: string
  replacement_value: number | string
  rule_profile: string
}

function initialValues(magazine: Magazine | null): FormValues {
  return {
    issn: magazine?.issn ?? '',
    title: magazine?.title ?? '',
    publisher: magazine?.publisher ?? '',
    language: magazine?.language ?? '',
    description: magazine?.description ?? '',
    age_rating: magazine?.age_rating ?? '',
    genres: magazine?.genres.map((g) => String(g.id)) ?? [],
    shelf_location: magazine?.shelf_location ?? '',
    classification: magazine?.classification ?? '',
    replacement_value:
      magazine?.replacement_value == null ? '' : Number(magazine.replacement_value),
    rule_profile: magazine?.rule_profile == null ? '' : String(magazine.rule_profile),
  }
}

/** Register a magazine title or edit one. Issues are added on the magazine's page. */
export function MagazineFormPage() {
  const params = useParams()
  const libraryId = Number(params.libraryId)
  const magazineId = params.magazineId ? Number(params.magazineId) : null
  const { data: magazine } = useApiData(
    () => (magazineId ? magazinesApi.get(libraryId, magazineId) : Promise.resolve(null)),
    `${libraryId}/${magazineId}`,
  )
  if (magazineId && !magazine) return <Loader />
  return <MagazineForm key={magazineId ?? 'new'} libraryId={libraryId} magazine={magazine} />
}

function MagazineForm({ libraryId, magazine }: { libraryId: number; magazine: Magazine | null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { user } = useAuth()
  const role = user?.staff_roles.find((s) => s.library_id === libraryId)?.role
  const canAddGenres = role === 'owner' || role === 'manager'
  const { data: genres, reload: reloadGenres } = useApiData(
    () => catalogApi.genres(libraryId),
    String(libraryId),
  )
  const [saving, setSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [genreModal, setGenreModal] = useState(false)

  const form = useForm<FormValues>({
    initialValues: initialValues(magazine),
    validate: {
      title: (value) => (value.trim() ? null : t('validation.required')),
      age_rating: (value) => (value ? null : t('catalog.ageRequired')),
    },
  })

  async function submit(values: FormValues) {
    setSaving(true)
    setFormError(null)
    const data = {
      issn: values.issn.trim(),
      title: values.title.trim(),
      publisher: values.publisher.trim(),
      language: values.language.trim(),
      description: values.description.trim(),
      age_rating: values.age_rating as AgeRating,
      genres: values.genres.map(Number),
      shelf_location: values.shelf_location.trim(),
      classification: values.classification.trim(),
      replacement_value: values.replacement_value === '' ? null : Number(values.replacement_value),
      rule_profile: values.rule_profile === '' ? null : Number(values.rule_profile),
    }
    try {
      const saved = magazine
        ? await magazinesApi.update(libraryId, magazine.id, data)
        : await magazinesApi.create(libraryId, data)
      notifications.show({
        color: 'green',
        message: t(magazine ? 'catalog.saved' : 'magazines.created', { title: saved.title }),
      })
      void navigate(`/libraries/${libraryId}/magazines/${saved.id}`)
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        form.setErrors(err.fieldErrors)
      } else {
        setFormError(err instanceof ApiError ? err.message : t('errors.unexpected'))
      }
    } finally {
      setSaving(false)
    }
  }

  const backTo = magazine
    ? `/libraries/${libraryId}/magazines/${magazine.id}`
    : `/libraries/${libraryId}/catalog?type=magazines`

  return (
    <Stack py="md">
      <Anchor component={Link} to={backTo} size="sm">
        <Group gap={4}>
          <ArrowLeftIcon size={16} />
          {t(magazine ? 'magazines.backToMagazine' : 'magazines.back')}
        </Group>
      </Anchor>
      <Title order={2}>{t(magazine ? 'magazines.editTitle' : 'magazines.addTitle')}</Title>
      {!magazine && <Text c="dimmed">{t('magazines.addHint')}</Text>}

      <form onSubmit={form.onSubmit((values) => void submit(values))} noValidate>
        <Stack>
          <Card>
            <Stack gap="sm">
              <Title order={4}>{t('magazines.data')}</Title>
              <TextInput
                label={t('catalog.fields.title')}
                withAsterisk
                {...form.getInputProps('title')}
              />
              <SimpleGrid cols={{ base: 1, xs: 3 }}>
                <TextInput
                  label={t('magazines.fields.issn')}
                  description={t('magazines.issnHint')}
                  placeholder="0034-7051"
                  {...form.getInputProps('issn')}
                />
                <TextInput
                  label={t('catalog.fields.publisher')}
                  {...form.getInputProps('publisher')}
                />
                <TextInput
                  label={t('catalog.fields.language')}
                  {...form.getInputProps('language')}
                />
              </SimpleGrid>
              <Textarea
                label={t('magazines.fields.description')}
                rows={4}
                resize="vertical"
                {...form.getInputProps('description')}
              />
            </Stack>
          </Card>

          <Card>
            <Stack gap="sm">
              <Title order={4}>{t('catalog.libraryData')}</Title>
              <SimpleGrid cols={{ base: 1, sm: 2 }}>
                <Select
                  label={t('catalog.fields.age_rating')}
                  withAsterisk
                  description={t('magazines.ageHint')}
                  data={AGE_RATINGS.map((r) => ({ value: r, label: t(`catalog.ageLong.${r}`) }))}
                  {...form.getInputProps('age_rating')}
                />
                <Stack gap={4}>
                  <MultiSelect
                    label={t('catalog.fields.genres')}
                    description={t('catalog.genresHint')}
                    data={(genres ?? []).map((g) => ({ value: String(g.id), label: g.name }))}
                    searchable
                    clearable
                    {...form.getInputProps('genres')}
                  />
                  {canAddGenres && (
                    <Anchor
                      component="button"
                      type="button"
                      size="sm"
                      onClick={() => setGenreModal(true)}
                    >
                      {t('catalog.newGenre')}
                    </Anchor>
                  )}
                </Stack>
                <TextInput
                  label={t('catalog.fields.shelf_location')}
                  placeholder={t('catalog.shelfPlaceholder')}
                  {...form.getInputProps('shelf_location')}
                />
                <TextInput
                  label={t('catalog.fields.classification')}
                  description={t('magazines.classificationHint')}
                  {...form.getInputProps('classification')}
                />
                <NumberInput
                  label={t('catalog.fields.replacement_value')}
                  description={t('magazines.replacementHint')}
                  placeholder={t('catalog.replacementPlaceholder')}
                  {...MONEY_INPUT}
                  min={0}
                  {...form.getInputProps('replacement_value')}
                />
              </SimpleGrid>
            </Stack>
          </Card>

          <Card>
            <RuleProfilePicker
              libraryId={libraryId}
              kind="magazine"
              value={form.values.rule_profile}
              savedValue={magazine?.rule_profile == null ? '' : String(magazine.rule_profile)}
              impact={magazine?.local_only_impact}
              onChange={(value) => form.setFieldValue('rule_profile', value)}
            />
          </Card>

          {formError && <Alert color="red">{formError}</Alert>}
          <Group justify="flex-end">
            <Button variant="default" component={Link} to={backTo}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" loading={saving}>
              {t(magazine ? 'catalog.save' : 'magazines.create')}
            </Button>
          </Group>
        </Stack>
      </form>

      <NewGenreModal
        opened={genreModal}
        libraryId={libraryId}
        onClose={() => setGenreModal(false)}
        onCreated={(id) => {
          reloadGenres()
          form.setFieldValue('genres', [...form.values.genres, String(id)])
          setGenreModal(false)
        }}
      />
    </Stack>
  )
}
