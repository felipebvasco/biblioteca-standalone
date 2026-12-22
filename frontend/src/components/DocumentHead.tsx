import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { useAuth } from '../auth/useAuth'
import { useLibrary } from '../auth/useLibrary'
import { faviconFor, pageTitleKey } from '../utils/documentHead'

function setLink(rel: string, href: string, type?: string) {
  let link = document.head.querySelector<HTMLLinkElement>(`link[rel="${rel}"]`)
  if (!link) {
    link = document.createElement('link')
    link.rel = rel
    document.head.appendChild(link)
  }
  link.href = href
  if (type) link.type = type
}

/**
 * The browser tab follows the library: "Page · Library name" and the library's icon.
 * Until the library is known (or before the setup), the software's own name and icon.
 */
export function DocumentHead() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const branding = useLibrary().library?.branding ?? null
  const name = branding?.name ?? t('app.title')
  const { user } = useAuth()
  // The consent screen covers whatever page was asked for: it names itself.
  const key = user?.pending_documents?.length ? 'legal.gate.firstTitle' : pageTitleKey(pathname)
  const page = key ? t(key) : ''

  useEffect(() => {
    document.title = page ? `${page} · ${name}` : name
  }, [page, name])

  const icon = faviconFor(branding)
  const touch = branding?.favicon_url ? `${branding.favicon_url}&size=180` : null
  useEffect(() => {
    setLink('icon', icon.href, icon.type)
    if (touch) setLink('apple-touch-icon', touch)
  }, [icon.href, icon.type, touch])

  return null
}
