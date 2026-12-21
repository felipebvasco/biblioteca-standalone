import { Button, Group, Loader, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { cardsApi } from '../api/cards'
import { CardPhotoSection } from '../components/CardPhotoSection'
import { LibraryCardView } from '../components/LibraryCardView'
import { useApiData } from '../hooks/useApiData'

/** The member's digital card, the PDF to print, and the photo. */
export function MyCardPage() {
  const { t } = useTranslation()
  const { data, reload } = useApiData(() => cardsApi.mine())

  if (data === null) return <Loader m="md" />
  const { card } = data

  return (
    <Stack py="md" gap="lg">
      <div>
        <Title order={2}>{t('card.title')}</Title>
        <Text c="dimmed">{t('card.subtitle')}</Text>
      </div>

      {!card ? (
        <Text>{t('card.none')}</Text>
      ) : (
        <>
          <LibraryCardView
            card={card}
            fullName={data.full_name}
            photoUrl={data.photo_version ? cardsApi.photoUrl(data.photo_version) : null}
            qrUrl={cardsApi.qrUrl(card.number)}
          />
          <Group>
            <Button component="a" href={cardsApi.pdfUrl()} download>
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
