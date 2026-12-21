import { TextInput, type TextInputProps } from '@mantine/core'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { formatDate, parseBrDate } from '../utils/br'

type Props = Omit<TextInputProps, 'value' | 'onChange' | 'type'> & {
  /** ISO date (YYYY-MM-DD), or '' for none. */
  value?: string
  /** Gets the ISO date, '' when cleared, or the typed text while it is not a real date. */
  onChange: (value: string) => void
  /** Earliest ISO date accepted. */
  min?: string
}

function isoToBr(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  return match ? `${match[3]}/${match[2]}/${match[1]}` : iso
}

/**
 * Date typed as DD/MM/AAAA whatever the browser's language (the browser's own date picker
 * follows its language, so it showed mm/dd/yyyy for some people).
 */
export function DateField({ value = '', onChange, min, error, onBlur, ...props }: Props) {
  const { t } = useTranslation()
  const [text, setText] = useState(() => isoToBr(value))
  const [touched, setTouched] = useState(false)
  // Follow outside changes (a form reset or a loaded record).
  const [lastValue, setLastValue] = useState(value)
  if (value !== lastValue) {
    setLastValue(value)
    if (parseBrDate(text) !== value) setText(isoToBr(value))
  }

  const iso = parseBrDate(text)
  let ownError: string | null = null
  if (touched && text && !iso) ownError = t('validation.date')
  else if (iso && min && iso < min) ownError = t('validation.dateFrom', { date: isoToBr(min) })

  return (
    <TextInput
      {...props}
      inputMode="numeric"
      placeholder={t('fields.datePlaceholder')}
      maxLength={10}
      value={text}
      error={error || ownError}
      onChange={(event) => {
        const next = formatDate(event.currentTarget.value)
        setText(next)
        onChange(next === '' ? '' : (parseBrDate(next) ?? next))
      }}
      onBlur={(event) => {
        setTouched(true)
        onBlur?.(event)
      }}
    />
  )
}
