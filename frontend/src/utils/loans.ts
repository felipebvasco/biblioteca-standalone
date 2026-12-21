import type { TFunction } from 'i18next'

import type { Loan } from '../api/loans'

/** Page of the borrowed book, or of the magazine the issue belongs to. */
export function itemLink(loan: Pick<Loan, 'item' | 'library'>): string {
  return loan.item.kind === 'book'
    ? `/libraries/${loan.library.id}/catalog/${loan.item.id}`
    : `/libraries/${loan.library.id}/magazines/${loan.item.id}`
}

export function itemTitle(loan: Pick<Loan, 'item'>, t: TFunction): string {
  return loan.item.kind === 'book'
    ? loan.item.title
    : `${loan.item.title} · ${t('magazines.issueNumber', { number: loan.item.detail })}`
}
