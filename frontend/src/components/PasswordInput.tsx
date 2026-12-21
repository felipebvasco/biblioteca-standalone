import { PasswordInput as MantinePasswordInput, type PasswordInputProps } from '@mantine/core'
import { useTranslation } from 'react-i18next'

/** Mantine's password field with the show/hide button labelled in the user's language. */
export function PasswordInput(props: PasswordInputProps) {
  const { t } = useTranslation()
  return (
    <MantinePasswordInput
      visibilityToggleButtonProps={{ 'aria-label': t('fields.togglePassword') }}
      {...props}
    />
  )
}
