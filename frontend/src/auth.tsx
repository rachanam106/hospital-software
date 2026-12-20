import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, ApiError } from './api'
import type { Me } from './types'

type AuthCtx = {
  me: Me | null
  loading: boolean
  login: (u: string, p: string) => Promise<void>
  logout: () => Promise<void>
  refresh: () => Promise<void>
  setMe: (m: Me) => void
  can: (...caps: string[]) => boolean
  hasModule: (m: string) => boolean
}

const Ctx = createContext<AuthCtx>(null!)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      setMe(await api<Me>('/auth/me/'))
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) setMe(null)
      else throw e
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const login = async (username: string, password: string) => {
    setMe(await api<Me>('/auth/login/', { body: { username, password } }))
  }
  const logout = async () => {
    await api('/auth/logout/', { method: 'POST' })
    setMe(null)
  }
  const can = (...caps: string[]) => !!me && caps.some((c) => me.capabilities.includes(c))
  const hasModule = (m: string) => !!me?.specialty_config?.modules.includes(m)

  return <Ctx.Provider value={{ me, loading, login, logout, refresh, setMe, can, hasModule }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
