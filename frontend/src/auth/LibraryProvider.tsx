import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { ReactNode } from 'react'

import { ApiError } from '../api/client'
import { librariesApi, type LibraryDetail } from '../api/libraries'
import { LibraryContext } from './useLibrary'
import { useAuth } from './useAuth'

interface Loaded {
  library: LibraryDetail | null
  notConfigured: boolean
}

/**
 * Loads the library's public data once for the whole app (public pages included), and again
 * when the person logs in or out or their membership changes, since it carries that status.
 */
export function LibraryProvider({ children }: { children: ReactNode }) {
  const { user, loading: authLoading } = useAuth()
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [version, setVersion] = useState(0)
  // reload() resolves once the new data is in.
  const waiting = useRef<(() => void)[]>([])

  const userKey = user ? `${user.id}:${user.membership.status}` : 'anonymous'
  useEffect(() => {
    if (authLoading) return
    let current = true
    librariesApi
      .detail()
      .then(
        (library) => ({ library, notConfigured: false }),
        (error: unknown) => {
          if (!(error instanceof ApiError)) console.error(error)
          return { library: null, notConfigured: error instanceof ApiError && error.status === 404 }
        },
      )
      .then((result) => {
        if (!current) return
        setLoaded(result)
        waiting.current.splice(0).forEach((resolve) => resolve())
      })
    return () => {
      current = false
    }
  }, [authLoading, userKey, version])

  const reload = useCallback(
    () =>
      new Promise<void>((resolve) => {
        waiting.current.push(resolve)
        setVersion((v) => v + 1)
      }),
    [],
  )

  const value = useMemo(
    () => ({
      library: loaded?.library ?? null,
      loading: loaded === null,
      notConfigured: loaded?.notConfigured ?? false,
      reload,
    }),
    [loaded, reload],
  )
  return <LibraryContext.Provider value={value}>{children}</LibraryContext.Provider>
}
