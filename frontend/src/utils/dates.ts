/** Whole days from today (local) to an ISO date (YYYY-MM-DD); negative when past. */
export function daysUntil(isoDate: string, today: Date = new Date()): number {
  const [y, m, d] = isoDate.split('-').map(Number)
  const target = Date.UTC(y, m - 1, d)
  const now = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.round((target - now) / 86_400_000)
}

/** "qui., 11/12" style short date with weekday, in the interface language. */
export function shortDate(isoDate: string, language: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString(language, {
    weekday: 'short',
    day: '2-digit',
    month: '2-digit',
  })
}

export type Level = 'ok' | 'soon' | 'urgent'

/** Countdown level: sage 3+ days, honey 1-2 days, brick today or late. */
export function dueLevel(days: number): Level {
  if (days <= 0) return 'urgent'
  return days <= 2 ? 'soon' : 'ok'
}

/** "11/12/2026" style date, for a date (YYYY-MM-DD) or a timestamp. */
export function fullDate(iso: string, language: string): string {
  let date = new Date(iso)
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    const [y, m, d] = iso.split('-').map(Number)
    date = new Date(y, m - 1, d)
  }
  return date.toLocaleDateString(language, { day: '2-digit', month: '2-digit', year: 'numeric' })
}

/** Today as YYYY-MM-DD (local), e.g. for a date input's minimum. */
export function todayIso(today: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`
}
