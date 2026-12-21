import type { AppContext } from '../auth/contexts'

export interface NavItem {
  to: string
  labelKey: string
  /** Count shown next to the item (e.g. requests waiting for approval). */
  badge?: number
}

/**
 * The menu item for a page: the longest item path the page is under, so a book page
 * (/libraries/2/catalog/7), a magazine (/libraries/2/magazines/3) or a staff form
 * (/library/2/catalog/new, /library/2/magazines/new) lights up "Catalog".
 */
export function activeItemFor(items: NavItem[], pathname: string): string | undefined {
  const path = pathname.replace(
    /^\/librar(?:y|ies)\/(\d+)\/(?:catalog|magazines)/,
    '/libraries/$1/catalog',
  )
  return items
    .filter((item) => path === item.to || (item.to !== '/' && path.startsWith(`${item.to}/`)))
    .sort((a, b) => b.to.length - a.to.length)[0]?.to
}

/**
 * Menu for the active context. Only features that exist are listed;
 * new items are added here as each feature is built.
 */
export function navItemsFor(context: AppContext): NavItem[] {
  // Everyone's own data, and email language and reminders, last in every menu.
  return [
    ...contextItems(context),
    { to: '/profile', labelKey: 'nav.profile' },
    { to: '/preferences', labelKey: 'nav.preferences' },
  ]
}

function contextItems(context: AppContext): NavItem[] {
  const home: NavItem = { to: '/', labelKey: 'nav.home' }
  switch (context.kind) {
    case 'platform':
      return [
        home,
        { to: '/platform/libraries', labelKey: 'nav.platformLibraries' },
        { to: '/platform/legal', labelKey: 'nav.platformLegal' },
        { to: '/platform/audit', labelKey: 'nav.audit' },
      ]
    case 'staff': {
      const items: NavItem[] = [
        home,
        { to: `/libraries/${context.libraryId}/catalog`, labelKey: 'nav.catalog' },
        { to: `/library/${context.libraryId}/circulation`, labelKey: 'nav.circulation' },
        { to: `/library/${context.libraryId}/loans`, labelKey: 'nav.libraryLoans' },
        { to: `/library/${context.libraryId}/queues`, labelKey: 'nav.queues' },
        { to: `/library/${context.libraryId}/members`, labelKey: 'nav.members' },
        { to: `/library/${context.libraryId}/fines`, labelKey: 'nav.fines' },
        {
          to: `/library/${context.libraryId}/approvals`,
          labelKey: 'nav.approvals',
          badge: context.pendingRequests,
        },
      ]
      if (context.role === 'owner') {
        items.push({ to: `/library/${context.libraryId}/staff`, labelKey: 'nav.staff' })
      }
      if (context.role === 'owner' || context.role === 'manager') {
        items.push({ to: `/library/${context.libraryId}/dashboard`, labelKey: 'nav.dashboard' })
        items.push({ to: `/library/${context.libraryId}/audit`, labelKey: 'nav.audit' })
        items.push({
          to: `/library/${context.libraryId}/privacy`,
          labelKey: 'nav.privacy',
          badge: context.openPrivacyRequests,
        })
        items.push({ to: `/library/${context.libraryId}/settings`, labelKey: 'nav.settings' })
      }
      return items
    }
    case 'member':
      return [
        home,
        { to: `/libraries/${context.libraryId}/catalog`, labelKey: 'nav.catalog' },
        { to: '/loans', labelKey: 'nav.myLoans' },
        { to: '/card', labelKey: 'nav.card' },
        { to: `/libraries/${context.libraryId}`, labelKey: 'nav.myLibrary' },
        { to: '/libraries', labelKey: 'nav.libraries' },
      ]
    case 'visitor':
      return [home, { to: '/libraries', labelKey: 'nav.libraries' }]
  }
}
