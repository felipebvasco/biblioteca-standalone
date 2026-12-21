import type { TFunction } from 'i18next'

/** "dezembro de 2026" / "December 2026", or just the year when the month is unknown. */
export function issueDate(issue: { year: number; month: number | null }, language: string): string {
  if (!issue.month) return String(issue.year)
  return new Date(issue.year, issue.month - 1, 1).toLocaleDateString(language, {
    month: 'long',
    year: 'numeric',
  })
}

/** Month names for a select, in the interface language. */
export function monthOptions(language: string): { value: string; label: string }[] {
  return Array.from({ length: 12 }, (_, i) => ({
    value: String(i + 1),
    label: new Date(2026, i, 1).toLocaleDateString(language, { month: 'long' }),
  }))
}

export function currentYear(): number {
  return new Date().getFullYear()
}

/** "Nº 482" for a number; a named issue ("Edição especial") as typed. */
export function issueLabel(number: string, t: TFunction): string {
  return /^\d/.test(number) ? t('magazines.issueNumber', { number }) : number
}
