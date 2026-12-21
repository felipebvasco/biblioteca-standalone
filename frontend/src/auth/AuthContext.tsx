import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { authApi, type User } from '../api/auth'
import { ApiError, CONSENT_REQUIRED_EVENT } from '../api/client'
import i18n from '../i18n'
import { appLanguage, emailLanguage } from '../utils/language'

import { AuthContext } from './useAuth'

/** Use the person's saved language; save the current one if they never chose. */
function syncLanguage(user: User) {
  const current = emailLanguage(i18n.resolvedLanguage)
  if (user.language && user.language !== current) {
    void i18n.changeLanguage(appLanguage(user.language))
  } else if (!user.language) {
    authApi.updatePreferences({ language: current }).catch(() => undefined)
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    authApi
      .me()
      .then((me) => {
        setUser(me)
        syncLanguage(me)
      })
      .catch((error: unknown) => {
        // 401/403 simply means "not logged in".
        if (!(error instanceof ApiError)) console.error(error)
        setUser(null)
      })
      .finally(() => setLoading(false))
  }, [])

  const login = useCallback(async (cpf: string, password: string, rememberMe: boolean) => {
    const loggedIn = await authApi.login(cpf, password, rememberMe)
    setUser(loggedIn)
    syncLanguage(loggedIn)
    return loggedIn
  }, [])

  const logout = useCallback(async () => {
    await authApi.logout()
    setUser(null)
  }, [])

  const refresh = useCallback(async () => {
    setUser(await authApi.me())
  }, [])

  const forget = useCallback(() => setUser(null), [])

  // A new terms version published while logged in: reload the user to show the consent screen.
  useEffect(() => {
    const onConsentRequired = () => void refresh().catch(() => setUser(null))
    window.addEventListener(CONSENT_REQUIRED_EVENT, onConsentRequired)
    return () => window.removeEventListener(CONSENT_REQUIRED_EVENT, onConsentRequired)
  }, [refresh])

  const value = useMemo(
    () => ({ user, loading, login, logout, refresh, forget }),
    [user, loading, login, logout, refresh, forget],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
