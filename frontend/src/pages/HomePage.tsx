import { Alert, Anchor, Badge, Card, Group, SimpleGrid, Stack, Text, Title } from '@mantine/core'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useActiveContext } from '../auth/useActiveContext'
import { useAuth } from '../auth/useAuth'
import { useContextLabel } from '../components/contextLabel'
import { HealthStatus } from '../components/HealthStatus'
import { LoansSummary } from '../components/LoansSummary'
import { navItemsFor } from '../layout/navigation'

export function HomePage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const { active } = useActiveContext()
  const contextLabel = useContextLabel()
  const firstName = user?.full_name.split(' ')[0] ?? ''
  // Same items as the menu, minus Home itself.
  const shortcuts = navItemsFor(active).filter((item) => item.to !== '/')

  return (
    <Stack py="md" gap="lg">
      <div>
        <Title order={1}>{t('home.greeting', { name: firstName })}</Title>
        <Text c="dimmed" mt={4}>
          {t('home.actingAs', { context: contextLabel(active) })}
        </Text>
      </div>

      {active.kind === 'visitor' && (
        <Alert color="lilac" radius="lg" title={t('home.visitorTitle')}>
          {t('home.visitorText')}{' '}
          <Anchor component={Link} to="/libraries" fw={700}>
            {t('home.browseLibraries')}
          </Anchor>
        </Alert>
      )}

      {active.kind === 'member' && <LoansSummary />}

      {shortcuts.length > 0 && (
        <section aria-labelledby="shortcuts-title">
          <Title order={2} size="h3" id="shortcuts-title" mb="sm">
            {t('home.quickTitle')}
          </Title>
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }}>
            {shortcuts.map((item) => (
              <Card key={item.to} component={Link} to={item.to} className="hub-lift" padding="lg">
                <Group justify="space-between" wrap="nowrap" mb={6}>
                  <Text fw={800} fz="lg">
                    {t(item.labelKey)}
                  </Text>
                  {item.badge ? (
                    <Badge color="red" aria-label={t('nav.pending', { count: item.badge })}>
                      {item.badge}
                    </Badge>
                  ) : null}
                </Group>
                <Text c="dimmed" fz="sm">
                  {t(`home.cards.${item.labelKey.replace('nav.', '')}`)}
                </Text>
              </Card>
            ))}
          </SimpleGrid>
        </section>
      )}

      <HealthStatus />
    </Stack>
  )
}
