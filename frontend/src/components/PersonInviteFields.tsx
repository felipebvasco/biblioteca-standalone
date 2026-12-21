import { Grid, Text, TextInput } from '@mantine/core'
import { useTranslation } from 'react-i18next'

import { formatCpf } from '../utils/br'

export interface PersonInviteValues {
  cpf: string
  full_name: string
  email: string
}

interface FormLike {
  getInputProps: (path: string) => object
  setFieldValue: (path: string, value: string) => void
}

/** CPF of an existing account, or CPF + name + email to invite someone new. */
export function PersonInviteFields({ form, prefix = '' }: { form: FormLike; prefix?: string }) {
  const { t } = useTranslation()
  const path = (field: keyof PersonInviteValues) => `${prefix}${field}`
  return (
    <Grid>
      <Grid.Col span={12}>
        <TextInput
          label={t('fields.cpf')}
          placeholder="000.000.000-00"
          inputMode="numeric"
          withAsterisk
          {...form.getInputProps(path('cpf'))}
          onChange={(e) => form.setFieldValue(path('cpf'), formatCpf(e.currentTarget.value))}
        />
      </Grid.Col>
      <Grid.Col span={12}>
        <Text size="xs" c="dimmed">
          {t('staff.inviteHint')}
        </Text>
      </Grid.Col>
      <Grid.Col span={{ base: 12, sm: 6 }}>
        <TextInput label={t('fields.fullName')} {...form.getInputProps(path('full_name'))} />
      </Grid.Col>
      <Grid.Col span={{ base: 12, sm: 6 }}>
        <TextInput
          label={t('fields.email')}
          type="email"
          {...form.getInputProps(path('email'))}
        />
      </Grid.Col>
    </Grid>
  )
}
