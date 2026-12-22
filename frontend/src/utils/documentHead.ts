import { matchPath } from 'react-router'

import type { Branding } from '../api/branding'
import { brandInitials } from '../components/LibraryBrand'

/** Each route's name in the tab title (most specific first). */
const PAGE_TITLES: [string, string][] = [
  ['/', 'nav.home'],
  ['/loans', 'nav.myLoans'],
  ['/card', 'nav.card'],
  ['/profile', 'nav.profile'],
  ['/preferences', 'nav.preferences'],
  ['/library/privacy', 'nav.myPrivacy'],
  ['/library', 'nav.myLibrary'],
  ['/catalog/*', 'nav.catalog'],
  ['/magazines/*', 'nav.catalog'],
  ['/staff/approvals', 'nav.approvals'],
  ['/staff/circulation', 'nav.circulation'],
  ['/staff/loans', 'nav.libraryLoans'],
  ['/staff/queues', 'nav.queues'],
  ['/staff/members', 'nav.members'],
  ['/staff/fines', 'nav.fines'],
  ['/staff/catalog/*', 'nav.catalog'],
  ['/staff/magazines/*', 'nav.catalog'],
  ['/staff/dashboard', 'nav.dashboard'],
  ['/staff/settings', 'nav.settings'],
  ['/staff/audit', 'nav.audit'],
  ['/staff/privacy', 'nav.privacy'],
  ['/staff/team', 'nav.staff'],
  ['/staff/library-data', 'nav.libraryData'],
  ['/staff/legal', 'nav.legal'],
  ['/login', 'auth.login.title'],
  ['/register', 'auth.register.title'],
  ['/forgot-password', 'auth.forgot.title'],
  ['/reset-password', 'auth.reset.title'],
  ['/verify-email', 'auth.verify.title'],
  ['/confirm-email', 'auth.verify.title'],
  ['/resend-verification', 'auth.resend.title'],
  ['/terms', 'legal.terms'],
  ['/privacy', 'legal.privacy'],
]

export function pageTitleKey(pathname: string): string | null {
  const found = PAGE_TITLES.find(([pattern]) => matchPath(pattern, pathname))
  return found ? found[1] : null
}

const HUB_ICON = '/favicon.svg'

/** No logo: the library's initials on its color, drawn as an SVG (no request). */
export function initialsIcon(branding: Branding): string | null {
  const palette = branding.palette
  if (!palette) return null
  const color = palette.shades[palette.light]
  const text = brandInitials(branding.name) || branding.name.slice(0, 1).toUpperCase()
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">` +
    `<rect width="64" height="64" rx="13" fill="${color}"/>` +
    `<text x="32" y="33" font-family="Arial,Helvetica,sans-serif" font-weight="700" ` +
    `font-size="${text.length > 1 ? 28 : 36}" fill="#FFFFFF" text-anchor="middle" ` +
    `dominant-baseline="central">${text.replace(/[<>&"]/g, '')}</text></svg>`
  return `data:image/svg+xml,${encodeURIComponent(svg)}`
}

/** The tab icon: the logo; without one, the initials on the library's color; else the Hub's. */
export function faviconFor(branding: Branding | null): { href: string; type: string } {
  if (branding?.favicon_url) return { href: `${branding.favicon_url}&size=32`, type: 'image/png' }
  const initials = branding ? initialsIcon(branding) : null
  if (initials) return { href: initials, type: 'image/svg+xml' }
  return { href: HUB_ICON, type: 'image/svg+xml' }
}
