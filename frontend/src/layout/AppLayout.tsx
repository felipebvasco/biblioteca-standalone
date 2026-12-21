import {
  Anchor,
  AppShell,
  Badge,
  Burger,
  Button,
  Container,
  Group,
  NavLink,
  Stack,
  Text,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Outlet, useLocation, useNavigate } from 'react-router'

import { useActiveContext } from '../auth/useActiveContext'
import { useAuth } from '../auth/useAuth'
import { useLibrary } from '../auth/useLibrary'
import type { Branding } from '../api/branding'
import { ContextSwitcher } from '../components/ContextSwitcher'
import { LanguageSwitcher } from '../components/LanguageSwitcher'
import { BrandStyle, LibraryMark } from '../components/LibraryBrand'
import { Logo } from '../components/Logo'
import { ThemeSwitch } from '../components/ThemeSwitch'
import { activeItemFor, navItemsFor } from './navigation'

/** A library with its own logo or color leads the header; the Hub is named at the bottom. */
function hasOwnLook(branding: Branding | null): boolean {
  return Boolean(branding && (branding.logo_url || branding.palette))
}

function useLogout() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  return async () => {
    await logout()
    await navigate('/login')
  }
}

/**
 * Logged in (`withContext`), the language, theme and logout controls move into the side
 * menu on phones, so the header fits narrow screens.
 */
function Header({
  burger,
  withContext = false,
  branding = null,
}: {
  burger?: ReactNode
  withContext?: boolean
  branding?: Branding | null
}) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const handleLogout = useLogout()
  const wide = withContext ? 'sm' : undefined
  const ownLook = hasOwnLook(branding)

  return (
    <Group h="100%" px="md" justify="space-between" wrap="nowrap">
      <Group gap="sm" wrap="nowrap">
        {burger}
        <Anchor
          component={Link}
          to="/"
          underline="never"
          aria-label={ownLook ? branding!.name : t('app.title')}
          style={{ minWidth: 0 }}
        >
          {ownLook ? <LibraryMark branding={branding!} /> : <Logo />}
        </Anchor>
      </Group>
      <Group gap="sm" wrap="nowrap">
        {user && (
          <>
            {withContext && <ContextSwitcher />}
            <Text size="sm" visibleFrom="md">
              {user.full_name}
            </Text>
            <Button
              variant="subtle"
              size="xs"
              visibleFrom={wide}
              onClick={() => void handleLogout()}
            >
              {t('auth.logout')}
            </Button>
          </>
        )}
        <Group gap="sm" wrap="nowrap" visibleFrom={wide}>
          <LanguageSwitcher />
          <ThemeSwitch />
        </Group>
      </Group>
    </Group>
  )
}

/** Layout for logged-in users: header, role-based side menu and page content. */
export function AppLayout() {
  const { t } = useTranslation()
  const { active } = useActiveContext()
  const location = useLocation()
  const [opened, { toggle, close }] = useDisclosure()
  const items = navItemsFor(active)
  const activeTo = activeItemFor(items, location.pathname)
  const handleLogout = useLogout()
  const branding = useLibrary().library?.branding ?? null

  return (
    <AppShell
      header={{ height: 68 }}
      navbar={{ width: 220, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <BrandStyle branding={branding} />
        <Header
          withContext
          branding={branding}
          burger={
            <Burger
              opened={opened}
              onClick={toggle}
              hiddenFrom="sm"
              size="sm"
              aria-label={t('nav.menu')}
            />
          }
        />
      </AppShell.Header>
      <AppShell.Navbar p="xs" aria-label={t('nav.menu')}>
        {items.map((item) => (
          <NavLink
            key={item.to}
            component={Link}
            to={item.to}
            label={t(item.labelKey)}
            active={item.to === activeTo}
            rightSection={
              item.badge ? (
                <Badge
                  size="sm"
                  color="red"
                  circle
                  aria-label={t('nav.pending', { count: item.badge })}
                >
                  {item.badge}
                </Badge>
              ) : undefined
            }
            onClick={close}
          />
        ))}
        {/* On phones these leave the header (see Header). */}
        <Stack
          gap="sm"
          mt="lg"
          pt="md"
          px="xs"
          hiddenFrom="sm"
          style={{ borderTop: '1px solid var(--hub-input-border)' }}
        >
          <Group gap="sm">
            <LanguageSwitcher />
            <ThemeSwitch />
          </Group>
          <Button variant="light" onClick={() => void handleLogout()}>
            {t('auth.logout')}
          </Button>
        </Stack>
      </AppShell.Navbar>
      <AppShell.Main>
        <Container size="lg">
          <div key={location.pathname} className="hub-page">
            <Outlet />
          </div>
          <LegalLinks withHubName={hasOwnLook(branding)} />
        </Container>
      </AppShell.Main>
    </AppShell>
  )
}

/** Links to the legal documents, shown at the bottom of every page. */
function LegalLinks({ withHubName = false }: { withHubName?: boolean }) {
  const { t } = useTranslation()
  return (
    <Group gap="md" justify="center" py="md">
      {/* The library's logo replaces the Hub's in the header: the software is still named here. */}
      {withHubName && (
        <Text size="xs" c="dimmed">
          {t('app.title')}
        </Text>
      )}
      <Anchor component={Link} to="/terms" size="xs" c="dimmed">
        {t('legal.terms')}
      </Anchor>
      <Anchor component={Link} to="/privacy" size="xs" c="dimmed">
        {t('legal.privacy')}
      </Anchor>
    </Group>
  )
}

/** Layout for public pages (login, sign-up, email links); also wraps the consent screen. */
export function PublicLayout({ children }: { children?: ReactNode }) {
  const location = useLocation()
  // The library's look on every page, the login included (one library per installation).
  const branding = useLibrary().library?.branding ?? null
  return (
    <AppShell header={{ height: 68 }} padding="md">
      <AppShell.Header>
        <BrandStyle branding={branding} />
        <Header branding={branding} />
      </AppShell.Header>
      <AppShell.Main>
        <Container size="md">
          <div key={location.pathname} className="hub-page">
            {children ?? <Outlet />}
          </div>
          <LegalLinks withHubName={hasOwnLook(branding)} />
        </Container>
      </AppShell.Main>
    </AppShell>
  )
}
