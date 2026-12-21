import type { TFunction } from 'i18next'

import type { RequestStatus } from '../api/privacy'

export function statusColor(status: RequestStatus): string {
  return { received: 'blue', in_review: 'lilac', answered: 'green', refused: 'red' }[status]
}

/** The 15-day countdown of an open request: green, yellow in the last 3 days, red today or late. */
export function deadline(daysLeft: number, t: TFunction): { color: string; label: string } {
  if (daysLeft < 0) return { color: 'red', label: t('privacy.deadline.late', { count: -daysLeft }) }
  if (daysLeft === 0) return { color: 'red', label: t('privacy.deadline.today') }
  return {
    color: daysLeft <= 3 ? 'yellow' : 'green',
    label: t('privacy.deadline.left', { count: daysLeft }),
  }
}
