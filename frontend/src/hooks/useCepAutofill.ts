import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { authApi } from '../api/auth'
import { ApiError } from '../api/client'
import { formatCep, onlyDigits } from '../utils/br'

interface AddressForm {
  setFieldValue: (path: 'cep', value: string) => void
  setValues: (values: { street: string; neighborhood: string; city: string; state: string }) => void
  setFieldError: (path: 'cep', error: string) => void
  clearFieldError: (path: 'cep') => void
}

/** Formats the CEP field and fills the address when 8 digits are typed. */
export function useCepAutofill(form: AddressForm) {
  const { t } = useTranslation()
  const [loading, setLoading] = useState(false)

  async function fill(cep: string) {
    setLoading(true)
    try {
      const address = await authApi.lookupCep(cep)
      form.setValues({
        street: address.street,
        neighborhood: address.neighborhood,
        city: address.city,
        state: address.state,
      })
      form.clearFieldError('cep')
    } catch (err) {
      // Not fatal: the address can still be typed by hand.
      form.setFieldError(
        'cep',
        err instanceof ApiError && err.code === 'cep_not_found'
          ? t('address.cepNotFound')
          : t('address.cepUnavailable'),
      )
    } finally {
      setLoading(false)
    }
  }

  function onCepChange(value: string) {
    const formatted = formatCep(value)
    form.setFieldValue('cep', formatted)
    const digits = onlyDigits(formatted)
    if (digits.length === 8) void fill(digits)
  }

  return { loading, onCepChange }
}
