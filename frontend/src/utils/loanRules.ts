import type { TFunction } from 'i18next'

import type { LoanProfile, LoanRule, LoanSettings } from '../api/loans'

type General = Pick<LoanSettings, 'loan_days' | 'renewals_allowed' | 'fine_days'>
export type RuleKey = keyof General

export const RULE_KEYS: RuleKey[] = ['loan_days', 'renewals_allowed', 'fine_days']

/** Limits of each rule, as in the API. */
export const RULE_LIMITS: Record<RuleKey, [number, number]> = {
  loan_days: [1, 90],
  renewals_allowed: [0, 10],
  fine_days: [5, 120],
}

/** "7 dias", "sem renovação", "30 dias" */
export function ruleValue(key: RuleKey, value: number, t: TFunction): string {
  if (key === 'renewals_allowed') return t('rules.renewals', { count: value })
  return t('rules.days', { count: value })
}

/** The rule a profile gives, field by field (its value or the general one). */
export function effective(profile: LoanProfile | null, general: General): General {
  return {
    loan_days: profile?.loan_days ?? general.loan_days,
    renewals_allowed: profile?.renewals_allowed ?? general.renewals_allowed,
    fine_days: profile?.fine_days ?? general.fine_days,
  }
}

/** For the profile list: what differs from the general rule. */
export function profileSummary(profile: LoanProfile, general: General, t: TFunction): string {
  if (profile.local_only) return t('rules.localOnly')
  const parts = RULE_KEYS.filter(
    (key) => profile[key] !== null && profile[key] !== general[key],
  ).map((key) => t(`rules.diff.${key}`, { value: ruleValue(key, profile[key] as number, t) }))
  if (parts.length === 0) return t('rules.sameAsGeneral')
  const line = parts.join(' · ')
  return line.charAt(0).toUpperCase() + line.slice(1)
}

/** The whole rule, in one line (book form). */
export function fullRule(profile: LoanProfile | null, general: General, t: TFunction): string {
  if (profile?.local_only) return t('rules.localOnlyFull')
  const rule = effective(profile, general)
  return t('rules.full', {
    loan: ruleValue('loan_days', rule.loan_days, t),
    renewals: ruleValue('renewals_allowed', rule.renewals_allowed, t),
    fine: ruleValue('fine_days', rule.fine_days, t),
  })
}

/** For members in the catalog: only what differs ('' when the general rule applies). */
export function memberRule(rule: LoanRule | undefined, t: TFunction): string {
  if (!rule || rule.local_only) return ''
  const parts: string[] = []
  if (rule.loan_days !== null) {
    parts.push(t('rules.loanOf', { value: ruleValue('loan_days', rule.loan_days, t) }))
  }
  if (rule.renewals_allowed !== null) {
    parts.push(ruleValue('renewals_allowed', rule.renewals_allowed, t))
  }
  return parts.join(' · ')
}
