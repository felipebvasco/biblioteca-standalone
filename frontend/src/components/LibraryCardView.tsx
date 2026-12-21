import { Badge, Box, Group, Stack, Text } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { initials, type MyCard } from '../api/cards'
import { LibraryLogo } from './LibraryBrand'
import { fullDate } from '../utils/dates'

/** Card colors stay the same in light and dark mode, like a real card. */
const CARD_BG = '#8E5F5B'
const CARD_TEXT = '#FFF7F7'
const CARD_LINE = 'rgba(255, 247, 247, 0.35)'

/** The member's digital card at one library: what staff see at the desk. Never the CPF. */
export function LibraryCardView({
  card,
  fullName,
  photoUrl,
  qrUrl,
}: {
  card: MyCard
  fullName: string
  /** null = no photo (the initials are shown). */
  photoUrl: string | null
  qrUrl: string
}) {
  const { t, i18n } = useTranslation()
  const palette = card.branding?.palette
  // A library's color is picked so white text on it passes 4.5:1; the Hub's card keeps its tint.
  const background = palette ? palette.shades[palette.light] : CARD_BG
  const text = palette ? '#FFFFFF' : CARD_TEXT
  const logo = card.branding?.logo_url
  return (
    <Box
      component="section"
      aria-label={t('card.ariaLabel', { library: card.library_name })}
      maw={520}
      p="lg"
      style={{
        background,
        color: text,
        borderRadius: 28,
        boxShadow: '0 18px 40px rgba(0, 0, 0, 0.25)',
      }}
    >
      <Stack gap="md">
        <Group justify="space-between" align="center" wrap="nowrap">
          <Group gap="sm" wrap="nowrap" style={{ minWidth: 0 }}>
            {logo && <LibraryLogo url={logo} size={44} />}
            <div style={{ minWidth: 0 }}>
              <Text size="xs" fw={800} tt="uppercase" style={{ letterSpacing: '0.12em' }}>
                Hub dos Livros
              </Text>
              <Text ff="heading" fz={22} fw={700} lh={1.2}>
                {card.library_name}
              </Text>
            </div>
          </Group>
          {card.blocked ? (
            <Badge size="lg" style={{ background: text, color: '#A8382B' }}>
              {t('card.blocked')}
            </Badge>
          ) : (
            <Badge
              size="lg"
              variant="outline"
              style={{ color: text, borderColor: text, background: 'transparent' }}
            >
              {t('card.active')}
            </Badge>
          )}
        </Group>

        <Group gap="lg" wrap="nowrap" align="center">
          {photoUrl ? (
            <img
              src={photoUrl}
              alt={t('card.photoAlt', { name: fullName })}
              width={104}
              height={128}
              style={{ objectFit: 'cover', borderRadius: 18, flex: 'none' }}
            />
          ) : (
            <Box
              role="img"
              aria-label={t('card.noPhoto')}
              w={104}
              h={128}
              style={{
                flex: 'none',
                borderRadius: 18,
                border: `2px dashed ${CARD_LINE}`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Text ff="heading" fz={40} fw={700}>
                {initials(fullName)}
              </Text>
            </Box>
          )}
          <Stack gap={8} style={{ minWidth: 0 }}>
            <Text fz={24} fw={800} lh={1.15}>
              {fullName}
            </Text>
            <div>
              <Text size="xs" fw={700} tt="uppercase" style={{ letterSpacing: '0.08em' }}>
                {t('card.number')}
              </Text>
              <Text fz={22} fw={800} style={{ letterSpacing: '0.08em' }}>
                {card.number}
              </Text>
            </div>
            <div>
              <Text size="xs" fw={700} tt="uppercase" style={{ letterSpacing: '0.08em' }}>
                {t('card.memberSince')}
              </Text>
              <Text fw={700}>{fullDate(card.member_since, i18n.language)}</Text>
            </div>
          </Stack>
        </Group>

        <Group
          gap="md"
          wrap="nowrap"
          align="center"
          pt="md"
          style={{ borderTop: `2px solid ${CARD_LINE}` }}
        >
          <Box
            p={6}
            style={{ background: '#FFFFFF', borderRadius: 12, flex: 'none', lineHeight: 0 }}
          >
            <img
              src={qrUrl}
              alt={t('card.qrAlt', { number: card.number })}
              width={116}
              height={116}
            />
          </Box>
          <Text size="sm" lh={1.45}>
            {t('card.showAtDesk')}{' '}
            {card.blocked &&
              (card.block_ends_on
                ? t('card.blockedUntil', { date: fullDate(card.block_ends_on, i18n.language) })
                : t('card.blockedHint'))}
          </Text>
        </Group>
      </Stack>
    </Box>
  )
}
