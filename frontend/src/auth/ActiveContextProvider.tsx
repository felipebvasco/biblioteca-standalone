import { useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { buildContexts, pickContext } from './contexts'
import { ActiveContextContext } from './useActiveContext'
import { useAuth } from './useAuth'

const STORAGE_KEY = 'activeContext'

/** Must be rendered only for logged-in users. */
export function ActiveContextProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  const [savedId, setSavedId] = useState(() => localStorage.getItem(STORAGE_KEY))

  const contexts = useMemo(() => (user ? buildContexts(user) : []), [user])
  const active = pickContext(contexts, savedId)

  const setActive = useCallback((id: string) => {
    localStorage.setItem(STORAGE_KEY, id)
    setSavedId(id)
  }, [])

  const value = useMemo(() => ({ contexts, active, setActive }), [contexts, active, setActive])
  if (!active) return null
  return <ActiveContextContext.Provider value={value}>{children}</ActiveContextContext.Provider>
}
