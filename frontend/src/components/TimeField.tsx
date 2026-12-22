import { TextInput, type TextInputProps } from '@mantine/core'

import { formatTime, isTime } from '../utils/time'

type Props = Omit<TextInputProps, 'value' | 'onChange' | 'type'> & {
  /** "HH:MM" (24 h), or '' for none. */
  value?: string
  /** Gets what was typed, with the colon put in: "8" → "8", "083" → "08:3", "0830" → "08:30". */
  onChange: (value: string) => void
}

/**
 * Time typed as HH:MM, 24 hours, whatever the browser's language (the browser's own time
 * field follows its language, so it showed AM/PM for some people).
 */
export function TimeField({ value = '', onChange, error, ...props }: Props) {
  const invalid = value.length === 5 && !isTime(value)
  return (
    <TextInput
      {...props}
      inputMode="numeric"
      placeholder="08:00"
      maxLength={5}
      w={props.w ?? 84}
      value={value}
      error={error || (invalid ? ' ' : undefined)}
      onChange={(event) => onChange(formatTime(event.currentTarget.value))}
    />
  )
}
