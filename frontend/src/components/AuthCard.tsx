import { Center, Container, Paper, Stack, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'

import { BookMark } from './Logo'

interface AuthCardProps {
  title: string
  subtitle?: string
  size?: 'xs' | 'sm' | 'md'
  children: ReactNode
}

/** Centered card used by the login, sign-up and password pages. */
export function AuthCard({ title, subtitle, size = 'xs', children }: AuthCardProps) {
  return (
    <Container size={size} py="xl" px={0}>
      <Center mb="md">
        <BookMark size={64} />
      </Center>
      <Paper shadow="md" p="xl" radius="xl">
        <Stack>
          <div>
            <Title order={2}>{title}</Title>
            {subtitle && (
              <Text c="dimmed" size="sm" mt={4}>
                {subtitle}
              </Text>
            )}
          </div>
          {children}
        </Stack>
      </Paper>
    </Container>
  )
}
