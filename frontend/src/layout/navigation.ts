import type { AppContext } from '../auth/contexts'

export interface NavItem {
  to: string
  labelKey: string
  /** Count shown next to the item (e.g. requests waiting for approval). */
  badge?: number
}

/**
 * The menu item for a page: the longest item path the page is under, so a book page
 * (/catalog/7), a magazine (/magazines/3) or a staff form (/staff/catalog/new,
 * /staff/magazines/3/edit) lights up "Catalog".
 */
export function activeItemFor(items: NavItem[], pathname: string): string | undefined {
  const path = pathname.replace(/^(?:\/staff)?\/(?:catalog|magazines)(?=\/|$)/, '/catalog')
  return items
    .filter((item) => path === item.to || (item.to !== '/' && path.startsWith(`${item.to}/`)))
    .sort((a, b) => b.to.length - a.to.length)[0]?.to
}

/**
 * Menu for the active view. Only features that exist are listed;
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
  const catalog: NavItem = { to: '/catalog', labelKey: 'nav.catalog' }
  switch (context.kind) {
    case 'staff': {
      const items: NavItem[] = [
        home,
        catalog,
        { to: '/staff/circulation', labelKey: 'nav.circulation' },
        { to: '/staff/loans', labelKey: 'nav.libraryLoans' },
        { to: '/staff/queues', labelKey: 'nav.queues' },
        { to: '/staff/members', labelKey: 'nav.members' },
        { to: '/staff/fines', labelKey: 'nav.fines' },
        { to: '/staff/approvals', labelKey: 'nav.approvals', badge: context.pendingRequests },
      ]
      if (context.role === 'owner' || context.role === 'manager') {
        items.push({ to: '/staff/dashboard', labelKey: 'nav.dashboard' })
        items.push({ to: '/staff/audit', labelKey: 'nav.audit' })
        items.push({
          to: '/staff/privacy',
          labelKey: 'nav.privacy',
          badge: context.openPrivacyRequests,
        })
        items.push({ to: '/staff/settings', labelKey: 'nav.settings' })
      }
      if (context.role === 'owner') {
        items.push({ to: '/staff/team', labelKey: 'nav.staff' })
        items.push({ to: '/staff/library-data', labelKey: 'nav.libraryData' })
        items.push({ to: '/staff/legal', labelKey: 'nav.legal' })
      }
      return items
    }
    case 'member':
      return [
        home,
        catalog,
        { to: '/loans', labelKey: 'nav.myLoans' },
        { to: '/card', labelKey: 'nav.card' },
        { to: '/library', labelKey: 'nav.myLibrary' },
        { to: '/library/privacy', labelKey: 'nav.myPrivacy' },
      ]
    case 'account':
      return [
        home,
        catalog,
        { to: '/library', labelKey: 'nav.myLibrary' },
        { to: '/library/privacy', labelKey: 'nav.myPrivacy' },
      ]
  }
}
