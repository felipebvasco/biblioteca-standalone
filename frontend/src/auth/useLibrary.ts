import { createContext, useContext } from 'react'

import type { LibraryDetail } from '../api/libraries'

export interface LibraryState {
  /** The installation's library (null while loading or when it is not set up yet). */
  library: LibraryDetail | null
  loading: boolean
  /** True when the installation has no library yet (the setup was not completed). */
  notConfigured: boolean
  reload: () => Promise<void>
}

export const LibraryContext = createContext<LibraryState | null>(null)

/** The library this installation serves: name, contact, look and the reader's membership. */
export function useLibrary(): LibraryState {
  const value = useContext(LibraryContext)
  if (!value) throw new Error('useLibrary must be used inside <LibraryProvider>')
  return value
}
