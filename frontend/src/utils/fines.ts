import type { TFunction } from 'i18next'

import type { Fine, FineStatus } from '../api/fines'

export const FINE_COLORS: Record<FineStatus, string> = {
  open: 'red',
  pending: 'yellow',
  paid: 'green',
  waived: 'gray',
}

/** Unsettled fines block borrowing (open) or leaving the library (open or pending). */
export const isUnsettled = (fine: Pick<Fine, 'status'>) =>
  fine.status === 'open' || fine.status === 'pending'

/** Total of the fines still to be paid. */
export const owedTotal = (fines: Pick<Fine, 'status' | 'amount'>[]) =>
  fines.filter((f) => f.status === 'open').reduce((sum, f) => sum + Number(f.amount), 0)

/** Whole weeks since the fine was charged. */
export const weeksSince = (iso: string) =>
  Math.floor((Date.now() - new Date(iso).getTime()) / (7 * 86_400_000))

/** "Devolvido com 4 dias de atraso", "Item perdido · 3 dias de atraso", ... */
export function fineReason(fine: Fine, t: TFunction): string {
  if (fine.reason === 'late') return t('fines.reason.late', { count: fine.days_late })
  const base = t(`fines.reason.${fine.reason}`)
  return fine.days_late > 0 ? `${base} · ${t('fines.alsoLate', { count: fine.days_late })}` : base
}
