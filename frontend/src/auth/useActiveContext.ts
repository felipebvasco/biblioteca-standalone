import { createContext, useContext } from 'react'

import type { AppContext } from './contexts'

export interface ActiveContextState {
  contexts: AppContext[]
  active: AppContext
  setActive: (id: string) => void
}

export const ActiveContextContext = createContext<ActiveContextState | null>(null)

export function useActiveContext(): ActiveContextState {
  const value = useContext(ActiveContextContext)
  if (!value) throw new Error('useActiveContext must be used inside <ActiveContextProvider>')
  return value
}
