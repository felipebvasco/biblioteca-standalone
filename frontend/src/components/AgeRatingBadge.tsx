import { Badge } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import type { AgeRating } from '../api/catalog'

// The colors Brazilians know from the classificação indicativa, in the app's palette.
const COLORS: Record<AgeRating, string> = {
  L: 'green',
  '10': 'blue',
  '12': 'yellow',
  '14': 'hub',
  '16': 'red',
  '18': 'dark',
}

export function AgeRatingBadge({ rating, size = 'sm' }: { rating: AgeRating; size?: string }) {
  const { t } = useTranslation()
  return (
    <Badge color={COLORS[rating]} size={size} variant="filled" aria-label={t(`catalog.ageLong.${rating}`)}>
      {t(`catalog.age.${rating}`)}
    </Badge>
  )
}
