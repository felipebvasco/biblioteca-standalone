import { Grid, Loader, Select, TextInput } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { useCepAutofill } from '../hooks/useCepAutofill'
import { UF_LIST } from '../utils/br'

export interface AddressValues {
  cep: string
  street: string
  number: string
  complement: string
  neighborhood: string
  city: string
  state: string
}

type FieldName = keyof AddressValues

interface AddressFormLike {
  getInputProps: (path: FieldName) => object
  setFieldValue: (path: 'cep', value: string) => void
  setValues: (values: Partial<AddressValues>) => void
  setFieldError: (path: 'cep', error: string) => void
  clearFieldError: (path: 'cep') => void
}

/** Brazilian address block: CEP (fills the rest automatically), street, number... UF. */
export function AddressFields({ form }: { form: AddressFormLike }) {
  const { t } = useTranslation()
  const { loading, onCepChange } = useCepAutofill(form)

  return (
    <Grid>
      <Grid.Col span={{ base: 12, sm: 4 }}>
        <TextInput
          label={t('fields.cep')}
          placeholder="00000-000"
          inputMode="numeric"
          autoComplete="postal-code"
          withAsterisk
          rightSection={loading ? <Loader size="xs" /> : null}
          {...form.getInputProps('cep')}
          onChange={(e) => onCepChange(e.currentTarget.value)}
        />
      </Grid.Col>
      <Grid.Col span={{ base: 12, sm: 8 }}>
        <TextInput label={t('fields.street')} withAsterisk {...form.getInputProps('street')} />
      </Grid.Col>
      <Grid.Col span={{ base: 6, sm: 4 }}>
        <TextInput label={t('fields.number')} withAsterisk {...form.getInputProps('number')} />
      </Grid.Col>
      <Grid.Col span={{ base: 6, sm: 8 }}>
        <TextInput label={t('fields.complement')} {...form.getInputProps('complement')} />
      </Grid.Col>
      <Grid.Col span={{ base: 12, sm: 5 }}>
        <TextInput
          label={t('fields.neighborhood')}
          withAsterisk
          {...form.getInputProps('neighborhood')}
        />
      </Grid.Col>
      <Grid.Col span={{ base: 8, sm: 5 }}>
        <TextInput label={t('fields.city')} withAsterisk {...form.getInputProps('city')} />
      </Grid.Col>
      <Grid.Col span={{ base: 4, sm: 2 }}>
        <Select
          label={t('fields.state')}
          data={[...UF_LIST]}
          searchable
          withAsterisk
          {...form.getInputProps('state')}
        />
      </Grid.Col>
    </Grid>
  )
}
