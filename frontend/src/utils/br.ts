// Brazilian data formats: input masks and validation used by the forms.
// The API always receives digits only (or ISO dates); formatting is for display.

export function onlyDigits(value: string): string {
  return value.replace(/\D/g, '')
}

function applyPattern(digits: string, pattern: string): string {
  let result = ''
  let i = 0
  for (const char of pattern) {
    if (i >= digits.length) break
    if (char === '#') {
      result += digits[i]
      i += 1
    } else {
      result += char
    }
  }
  return result
}

/** 52998224725 -> 529.982.247-25 (works while typing). */
export function formatCpf(value: string): string {
  return applyPattern(onlyDigits(value).slice(0, 11), '###.###.###-##')
}

/** CNPJ, numeric or alphanumeric (since July 2026): 12.ABC.345/01DE-35 */
export function normalizeCnpj(value: string): string {
  return value.replace(/[^0-9A-Za-z]/g, '').toUpperCase().slice(0, 14)
}

export function formatCnpj(value: string): string {
  const chars = normalizeCnpj(value)
  const pattern = '##.###.###/####-##'
  let result = ''
  let i = 0
  for (const char of pattern) {
    if (i >= chars.length) break
    if (char === '#') {
      result += chars[i]
      i += 1
    } else {
      result += char
    }
  }
  return result
}

/** 01310100 -> 01310-100 */
export function formatCep(value: string): string {
  return applyPattern(onlyDigits(value).slice(0, 8), '#####-###')
}

/** Landline (00) 0000-0000 or mobile (00) 00000-0000. */
export function formatPhone(value: string): string {
  const digits = onlyDigits(value).slice(0, 11)
  return applyPattern(digits, digits.length > 10 ? '(##) #####-####' : '(##) ####-####')
}

/** 20051990 -> 20/05/1990 */
export function formatDate(value: string): string {
  return applyPattern(onlyDigits(value).slice(0, 8), '##/##/####')
}

/** "20/05/1990" -> "1990-05-20", or null if it is not a real date. */
export function parseBrDate(value: string): string | null {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value)
  if (!match) return null
  const [, dd, mm, yyyy] = match
  const date = new Date(Date.UTC(Number(yyyy), Number(mm) - 1, Number(dd)))
  const valid =
    date.getUTCFullYear() === Number(yyyy) &&
    date.getUTCMonth() === Number(mm) - 1 &&
    date.getUTCDate() === Number(dd)
  return valid ? `${yyyy}-${mm}-${dd}` : null
}

/** Full years on `today` for an ISO date (YYYY-MM-DD), like the backend's age_on. */
export function ageOn(isoDate: string, today: Date = new Date()): number {
  const [year, month, day] = isoDate.split('-').map(Number)
  const hadBirthday =
    today.getMonth() + 1 > month || (today.getMonth() + 1 === month && today.getDate() >= day)
  return today.getFullYear() - year - (hadBirthday ? 0 : 1)
}

export const MINIMUM_AGE = 15
export const ADULT_AGE = 18

function cpfCheckDigit(digits: string): number {
  const weight = digits.length + 1
  const total = [...digits].reduce((sum, d, i) => sum + Number(d) * (weight - i), 0)
  return ((total * 10) % 11) % 10
}

export function isValidCpf(value: string): boolean {
  const cpf = onlyDigits(value)
  if (cpf.length !== 11 || /^(\d)\1{10}$/.test(cpf)) return false
  return (
    cpfCheckDigit(cpf.slice(0, 9)) === Number(cpf[9]) &&
    cpfCheckDigit(cpf.slice(0, 10)) === Number(cpf[10])
  )
}

export const UF_LIST = [
  'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA',
  'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO',
] as const
