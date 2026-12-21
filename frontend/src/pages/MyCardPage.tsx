import { Anchor, Button, Group, Loader, SegmentedControl, Stack, Text, Title } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { cardsApi } from '../api/cards'
import { useActiveContext } from '../auth/useActiveContext'
import { CardPhotoSection } from '../components/CardPhotoSection'
import { LibraryCardView } from '../components/LibraryCardView'
import { useApiData } from '../hooks/useApiData'

/** The member's digital cards (one per library), the PDF to print, and the photo. */
export function MyCardPage() {
  const { t } = useTranslation()
  const { active } = useActiveContext()
  const { data, reload } = useApiData(() => cardsApi.mine())
  const [picked, setPicked] = useState<number | null>(null)

  if (data === null) return <Loader m="md" />

  const preferred = active.kind === 'member' ? active.libraryId : null
  const card =
    data.cards.find((c) => c.library_id === picked) ??
    data.cards.find((c) => c.library_id === preferred) ??
    data.cards[0]

  return (
    <Stack py="md" gap="lg">
      <div>
        <Title order={2}>{t('card.title')}</Title>
        <Text c="dimmed">{t('card.subtitle')}</Text>
      </div>

      {!card ? (
        <Text>
          {t('card.none')}{' '}
          <Anchor component={Link} to="/libraries" fw={700}>
            {t('home.browseLibraries')}
          </Anchor>
        </Text>
      ) : (
        <>
          {data.cards.length > 1 && (
            <SegmentedControl
              aria-label={t('card.pickLibrary')}
              style={{ alignSelf: 'flex-start' }}
              value={String(card.library_id)}
              onChange={(value) => setPicked(Number(value))}
              data={data.cards.map((c) => ({ value: String(c.library_id), label: c.library_name }))}
            />
          )}
          <LibraryCardView
            card={card}
            fullName={data.full_name}
            photoUrl={data.photo_version ? cardsApi.photoUrl(data.photo_version) : null}
            qrUrl={cardsApi.qrUrl(card.library_id, card.number)}
          />
          <Group>
            <Button component="a" href={cardsApi.pdfUrl(card.library_id)} download>
              {t('card.downloadPdf')}
            </Button>
          </Group>
          <CardPhotoSection
            hasPhoto={data.photo_version !== null}
            isMinor={data.is_minor}
            onChange={reload}
          />
        </>
      )}
    </Stack>
  )
}
