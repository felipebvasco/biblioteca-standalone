import {
  Alert,
  Box,
  Button,
  Card,
  ColorInput,
  FileButton,
  Group,
  Loader,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
  UnstyledButton,
} from '@mantine/core'
import { notifications } from '@mantine/notifications'
import { useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { type BrandingAdmin, brandingApi, type Palette } from '../api/branding'
import { ApiError } from '../api/client'
import { useAuth } from '../auth/useAuth'
import { useApiData } from '../hooks/useApiData'
import { contrastChecks, HUB_COLOR, HUB_PALETTE, isHexColor, palette } from '../utils/palette'
import { brandInitials, LibraryLogo } from './LibraryBrand'

const PRESETS = [
  { key: 'hub', color: HUB_COLOR },
  { key: 'blue', color: '#2F5D8A' },
  { key: 'green', color: '#3B7A57' },
  { key: 'purple', color: '#6A4C93' },
  { key: 'orange', color: '#E08A2E' },
  { key: 'yellow', color: '#F2D35B' },
]
const LOGO_TYPES = ['image/png', 'image/jpeg', 'image/webp']
const LOGO_MAX_BYTES = 1024 * 1024
const NAME_MAX = 60

/** Settings › Identidade visual: display name, logo and primary color. Owners and managers. */
export function BrandingSection({ libraryId }: { libraryId: number }) {
  const { t } = useTranslation()
  const { data, error, reload } = useApiData(
    () => brandingApi.get(libraryId),
    `branding:${libraryId}`,
  )
  if (error) return <Alert color="red">{t('errors.unexpected')}</Alert>
  if (!data) return <Loader />
  return (
    <BrandingForm
      // Keyed by library only: a logo change reloads the data without losing unsaved edits.
      key={libraryId}
      libraryId={libraryId}
      initial={data}
      onSaved={reload}
    />
  )
}

function BrandingForm({
  libraryId,
  initial,
  onSaved,
}: {
  libraryId: number
  initial: BrandingAdmin
  onSaved: () => void
}) {
  const { t } = useTranslation()
  const { refresh } = useAuth()
  const [name, setName] = useState(initial.display_name)
  const [color, setColor] = useState(initial.primary_color ?? HUB_COLOR)
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [logoError, setLogoError] = useState<string | null>(null)
  const [logoBusy, setLogoBusy] = useState(false)
  const [confirmReset, setConfirmReset] = useState(false)
  const resetFile = useRef<() => void>(null)

  const valid = isHexColor(color)
  // The Hub's own color previews the real Hub look (its theme palette), not one derived from it.
  const preview = useMemo(
    () => (valid && color.toUpperCase() !== HUB_COLOR ? palette(color) : HUB_PALETTE),
    [color, valid],
  )
  const savedColor = initial.primary_color ?? HUB_COLOR

  // A server error about the color no longer applies once the color changes (typed or picked).
  function changeColor(next: string) {
    setColor(next)
    setErrors(({ primary_color: _old, ...rest }) => rest)
  }
  const dirty = name.trim() !== initial.display_name || color.toUpperCase() !== savedColor

  async function afterChange(message: string) {
    notifications.show({ color: 'green', message })
    // The header, menu and colors follow the saved look.
    await refresh().catch(() => undefined)
    onSaved()
  }

  async function save(primary: string, displayName = name.trim()) {
    setSaving(true)
    setErrors({})
    try {
      await brandingApi.save(libraryId, { display_name: displayName, primary_color: primary })
      await afterChange(t('branding.saved'))
    } catch (err) {
      if (err instanceof ApiError && Object.keys(err.fieldErrors).length > 0) {
        setErrors(err.fieldErrors)
      } else {
        setErrors({ form: err instanceof ApiError ? err.message : t('errors.unexpected') })
      }
    } finally {
      setSaving(false)
    }
  }

  function submit() {
    if (!valid) return // the button is disabled; the field already shows the format
    // The Hub's own color is stored as "no color of its own" (the real Hub look).
    const upper = color.toUpperCase()
    void save(upper === HUB_COLOR ? '' : upper)
  }

  async function upload(file: File | null) {
    if (!file) return
    setLogoError(null)
    if (!LOGO_TYPES.includes(file.type)) {
      setLogoError(t('branding.logo.format'))
      return
    }
    if (file.size > LOGO_MAX_BYTES) {
      setLogoError(t('branding.logo.tooLarge'))
      return
    }
    setLogoBusy(true)
    try {
      await brandingApi.uploadLogo(libraryId, file)
      await afterChange(t('branding.logo.saved'))
    } catch (err) {
      setLogoError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setLogoBusy(false)
    }
  }

  async function removeLogo() {
    setLogoError(null)
    setLogoBusy(true)
    try {
      await brandingApi.removeLogo(libraryId)
      await afterChange(t('branding.logo.removed'))
    } catch (err) {
      setLogoError(err instanceof ApiError ? err.message : t('errors.unexpected'))
    } finally {
      setLogoBusy(false)
    }
  }

  const shownName = name.trim() || initial.registered_name
  const initialsText = brandInitials(shownName)

  return (
    <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg" style={{ alignItems: 'start' }}>
      <Stack>
        <Card>
          <Stack>
            <Title order={4}>{t('branding.nameAndLogo')}</Title>
            <TextInput
              label={t('branding.displayName')}
              description={t('branding.displayNameHint', { max: NAME_MAX })}
              placeholder={initial.registered_name}
              maxLength={NAME_MAX}
              value={name}
              onChange={(e) => {
                const value = e.currentTarget.value
                setName(value)
              }}
              error={errors.display_name}
            />
            <Group align="center" wrap="nowrap" gap="md">
              {initial.logo_url ? (
                <LibraryLogo url={initial.logo_url} size={88} />
              ) : (
                <Box
                  w={88}
                  h={88}
                  aria-hidden="true"
                  style={{
                    flex: 'none',
                    borderRadius: 14,
                    border: '1px dashed var(--mantine-color-hub-filled)',
                    background: 'var(--mantine-color-hub-light)',
                    color: 'var(--mantine-color-hub-filled)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontFamily: 'var(--mantine-font-family-headings)',
                    fontSize: 30,
                    fontWeight: 600,
                  }}
                >
                  {initialsText}
                </Box>
              )}
              <Stack gap={6}>
                <Group gap="xs">
                  <FileButton
                    resetRef={resetFile}
                    onChange={(file) => {
                      // Clear the input so the same file can be picked again after an error.
                      resetFile.current?.()
                      void upload(file)
                    }}
                    accept={LOGO_TYPES.join(',')}
                  >
                    {(props) => (
                      <Button {...props} loading={logoBusy}>
                        {initial.logo_url ? t('branding.logo.replace') : t('branding.logo.upload')}
                      </Button>
                    )}
                  </FileButton>
                  {initial.logo_url && (
                    <Button variant="default" disabled={logoBusy} onClick={() => void removeLogo()}>
                      {t('branding.logo.remove')}
                    </Button>
                  )}
                </Group>
                <Text size="xs" c="dimmed">
                  {t('branding.logo.hint')}
                </Text>
              </Stack>
            </Group>
            {logoError && (
              <Alert color="red" role="alert">
                {logoError}
              </Alert>
            )}
          </Stack>
        </Card>

        <Card>
          <Stack>
            <div>
              <Title order={4}>{t('branding.color')}</Title>
              <Text size="sm" c="dimmed">
                {t('branding.colorHint')}
              </Text>
            </div>
            <Group gap="xs" role="group" aria-label={t('branding.presets')}>
              {PRESETS.map((preset) => {
                const selected = valid && color.toUpperCase() === preset.color
                return (
                  <UnstyledButton
                    key={preset.key}
                    aria-label={t(`branding.preset.${preset.key}`)}
                    aria-pressed={selected}
                    onClick={() => changeColor(preset.color)}
                    w={44}
                    h={44}
                    style={{
                      borderRadius: '50%',
                      background: preset.color,
                      border: selected
                        ? '3px solid var(--mantine-color-text)'
                        : '2px solid var(--hub-surface)',
                      boxShadow: '0 0 0 1px var(--hub-input-border)',
                    }}
                  />
                )
              })}
            </Group>
            <ColorInput
              label={t('branding.hex')}
              format="hex"
              value={color}
              onChange={changeColor}
              swatches={[]}
              maw={220}
              error={errors.primary_color ?? (valid ? undefined : t('branding.colorInvalid'))}
            />
            {valid && <Shades palette={preview} />}
            {valid && <Contrast palette={preview} />}
            {errors.form && <Alert color="red">{errors.form}</Alert>}
            <Group justify="space-between">
              <Button
                variant="default"
                onClick={() => setConfirmReset(true)}
                disabled={!initial.primary_color}
              >
                {t('branding.reset')}
              </Button>
              <Button onClick={submit} loading={saving} disabled={!dirty || !valid}>
                {t('branding.save')}
              </Button>
            </Group>
            <Text size="xs" c="dimmed">
              {t('branding.audited')}
            </Text>
          </Stack>
        </Card>
      </Stack>

      <Stack gap="sm">
        <Text fw={700} size="sm">
          {t('branding.preview')}
        </Text>
        <MiniPreview
          palette={preview}
          scheme="light"
          name={shownName}
          initials={initialsText}
          logo={initial.logo_url}
        />
        <MiniPreview
          palette={preview}
          scheme="dark"
          name={shownName}
          initials={initialsText}
          logo={initial.logo_url}
        />
        <Text size="xs" c="dimmed">
          {t('branding.scope')}
        </Text>
      </Stack>

      <Modal
        opened={confirmReset}
        onClose={() => setConfirmReset(false)}
        title={t('branding.resetTitle')}
      >
        <Stack>
          <Text size="sm">{t('branding.resetBody')}</Text>
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirmReset(false)}>
              {t('common.cancel')}
            </Button>
            <Button
              loading={saving}
              onClick={() => {
                setConfirmReset(false)
                setColor(HUB_COLOR)
                // Only the color: the saved name stays, and so does any name being typed.
                void save('', initial.display_name)
              }}
            >
              {t('branding.reset')}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </SimpleGrid>
  )
}

function Shades({ palette: p }: { palette: Palette }) {
  const { t } = useTranslation()
  return (
    <div>
      <Text size="sm" fw={700} mb={6}>
        {t('branding.shades')}
      </Text>
      <Box
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(10, minmax(0, 1fr))',
          borderRadius: 10,
          overflow: 'hidden',
        }}
      >
        {p.shades.map((shade, i) => (
          <Box
            key={i}
            h={40}
            title={shade}
            style={{
              background: shade,
              outline: i === 6 ? '2px solid var(--mantine-color-text)' : undefined,
              outlineOffset: -2,
            }}
          />
        ))}
      </Box>
    </div>
  )
}

function Contrast({ palette: p }: { palette: Palette }) {
  const { t, i18n } = useTranslation()
  const format = new Intl.NumberFormat(i18n.resolvedLanguage, { maximumFractionDigits: 1 })
  return (
    <Stack gap={6}>
      <Text size="sm" fw={700}>
        {t('branding.contrast')}
      </Text>
      {contrastChecks(p).map((check) => (
        <Group
          key={check.key}
          justify="space-between"
          px="sm"
          py={6}
          style={{
            borderRadius: 10,
            background: check.ok
              ? 'var(--mantine-color-green-light)'
              : 'var(--mantine-color-red-light)',
          }}
        >
          <Text size="sm">{t(`branding.check.${check.key}`)}</Text>
          <Text size="sm" fw={700}>
            {format.format(check.ratio)}:1 · {check.ok ? t('branding.passes') : t('branding.fails')}
          </Text>
        </Group>
      ))}
      {p.adjusted && (
        <Alert color="yellow" p="sm">
          {t('branding.adjusted')}
        </Alert>
      )}
    </Stack>
  )
}

/** A small mock of the app in one color scheme, painted with the palette being edited. */
function MiniPreview({
  palette: p,
  scheme,
  name,
  initials,
  logo,
}: {
  palette: Palette
  scheme: 'light' | 'dark'
  name: string
  initials: string
  logo: string | null
}) {
  const { t } = useTranslation()
  const dark = scheme === 'dark'
  const main = p.shades[dark ? p.dark : p.light]
  const onMain = dark ? '#1F2232' : '#FFFFFF'
  return (
    <Box
      aria-label={dark ? t('branding.previewDark') : t('branding.previewLight')}
      role="img"
      style={{
        borderRadius: 16,
        overflow: 'hidden',
        background: dark ? '#1F2232' : '#FFF7F7',
        color: dark ? '#FDE8E9' : '#1F2232',
        border: dark ? undefined : '1px solid #F5D9DA',
      }}
    >
      <Group
        gap={10}
        px="md"
        py="sm"
        wrap="nowrap"
        style={{
          background: dark ? '#2A2E42' : '#FFF7F7',
          borderBottom: dark ? undefined : '1px solid #F5D9DA',
        }}
      >
        {logo ? (
          <LibraryLogo url={logo} size={32} />
        ) : (
          <Box
            w={32}
            h={32}
            style={{
              flex: 'none',
              borderRadius: 8,
              background: main,
              color: onMain,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: 800,
              fontSize: 13,
            }}
          >
            {initials}
          </Box>
        )}
        <Text fw={700} size="sm" truncate>
          {name}
        </Text>
      </Group>
      <Stack gap={10} p="md" align="flex-start">
        <Box
          px={14}
          py={8}
          style={{
            borderRadius: 28,
            background: main,
            color: onMain,
            fontWeight: 700,
            fontSize: 14,
          }}
        >
          {t('nav.catalog')}
        </Box>
        <Text size="sm">
          {t('branding.sampleBefore')}{' '}
          <span style={{ color: main, fontWeight: 700, textDecoration: 'underline' }}>
            {t('branding.sampleLink')}
          </span>{' '}
          {t('branding.sampleAfter')}
        </Text>
      </Stack>
    </Box>
  )
}
