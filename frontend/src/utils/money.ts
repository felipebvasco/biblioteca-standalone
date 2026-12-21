/** Amounts come from the API as strings ("12.50"); always shown in reais. */
export function brl(value: string | number, language = 'pt-BR'): string {
  return new Intl.NumberFormat(language, { style: 'currency', currency: 'BRL' }).format(
    Number(value),
  )
}

/** NumberInput props for an amount in reais. */
export const MONEY_INPUT = {
  prefix: 'R$ ',
  decimalScale: 2,
  fixedDecimalScale: true,
  decimalSeparator: ',',
  thousandSeparator: '.',
  allowNegative: false,
} as const
