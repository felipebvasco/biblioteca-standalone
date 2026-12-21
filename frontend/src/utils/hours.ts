import type { TFunction } from 'i18next'

import { shortDate } from './dates'

/** "8h" / "8h30" in Portuguese, "8:00" / "8:30" otherwise. Input is "HH:MM". */
export function timeLabel(hhmm: string, language: string): string {
  const [h, m] = hhmm.split(':').map(Number)
  if (language.startsWith('pt')) return m ? `${h}h${String(m).padStart(2, '0')}` : `${h}h`
  return `${h}:${String(m).padStart(2, '0')}`
}

export function hoursLabel(
  opens: string | null,
  closes: string | null,
  t: TFunction,
  language: string,
): string {
  if (!opens || !closes) return t('hours.closed')
  return t('hours.range', {
    opens: timeLabel(opens, language),
    closes: timeLabel(closes, language),
  })
}

/** "sex., 25/12" or "seg., 28/12 a qua., 30/12". */
export function dayRangeLabel(
  date: string,
  endDate: string | null,
  t: TFunction,
  language: string,
): string {
  const start = shortDate(date, language)
  return endDate && endDate !== date
    ? t('hours.dateRange', { from: start, to: shortDate(endDate, language) })
    : start
}

/** Monday-first weekday names in the interface language. */
export function weekdayName(weekday: number, language: string): string {
  // 2024-01-01 was a Monday.
  const name = new Date(2024, 0, 1 + weekday).toLocaleDateString(language, {
    weekday: 'long',
  })
  return name.charAt(0).toUpperCase() + name.slice(1)
}
