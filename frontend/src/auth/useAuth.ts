import { createContext, useContext } from 'react'

import type { LoginResult, User } from '../api/auth'

export interface AuthState {
  user: User | null
  loading: boolean
  login: (cpf: string, password: string, rememberMe: boolean) => Promise<LoginResult>
  logout: () => Promise<void>
  /** Reload the user (staff role and membership) after something changed them. */
  refresh: () => Promise<void>
  /** Forget the user without calling the API (the server already ended the session). */
  forget: () => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function useAuth(): AuthState {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside <AuthProvider>')
  return context
}
