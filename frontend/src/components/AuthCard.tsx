import { Center, Container, Paper, Stack, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'

import { useLibrary } from '../auth/useLibrary'
import { LibraryInitials, LibraryLogo } from './LibraryBrand'
import { BookMark } from './Logo'

interface AuthCardProps {
  title: string
  subtitle?: string
  size?: 'xs' | 'sm' | 'md'
  children: ReactNode
}

/** Centered card used by the login, sign-up and password pages. */
export function AuthCard({ title, subtitle, size = 'xs', children }: AuthCardProps) {
  const branding = useLibrary().library?.branding ?? null
  return (
    <Container size={size} py="xl" px={0}>
      <Center mb="md">
        {/* The library's mark (logo, or initials); the Hub's book before the library is known. */}
        {branding?.logo_url ? (
          <LibraryLogo url={branding.logo_url} size={72} />
        ) : branding ? (
          <LibraryInitials name={branding.name} size={64} />
        ) : (
          <BookMark size={64} />
        )}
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
