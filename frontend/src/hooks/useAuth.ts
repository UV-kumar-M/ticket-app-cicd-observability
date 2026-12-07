import { useCallback, useEffect, useState } from 'react'
import { getCurrentUser, login as loginRequest } from '../api/authApi'
import { isApiError, setUnauthorizedHandler } from '../api/client'
import { clearStoredToken, getStoredToken, setStoredToken } from '../api/tokenStore'
import type { User } from '../types/api'
import { requestErrorMessage } from './requestError'

export interface UseAuthResult {
  user: User | null
  loading: boolean
  error: string | null
  login: (email: string, password: string) => Promise<boolean>
  logout: (message?: string | null) => void
  clearError: () => void
}

export function useAuth(): UseAuthResult {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState<boolean>(() => Boolean(getStoredToken()))
  const [error, setError] = useState<string | null>(null)

  const logout = useCallback((message: string | null = null) => {
    clearStoredToken()
    setUser(null)
    setLoading(false)
    setError(message)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      logout('Your session expired. Please sign in again.')
    })
    return () => {
      setUnauthorizedHandler(null)
    }
  }, [logout])

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      return
    }

    const controller = new AbortController()
    let active = true

    getCurrentUser(controller.signal)
      .then((currentUser) => {
        if (!active) return
        setUser(currentUser)
        setError(null)
      })
      .catch((requestError: unknown) => {
        if (!active || controller.signal.aborted) return
        if (isApiError(requestError) && requestError.status === 401) {
          // The global unauthorized handler also clears state; keep message clear.
          clearStoredToken()
          setUser(null)
          setError('Your session expired. Please sign in again.')
          return
        }
        setError(requestErrorMessage(requestError, 'Could not restore your session.'))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [])

  async function login(email: string, password: string): Promise<boolean> {
    setLoading(true)
    setError(null)
    try {
      const token = await loginRequest(email, password)
      setStoredToken(token.access_token)
      const currentUser = await getCurrentUser()
      setUser(currentUser)
      setError(null)
      return true
    } catch (requestError: unknown) {
      clearStoredToken()
      setUser(null)
      if (isApiError(requestError) && requestError.status === 401) {
        setError('Incorrect email or password.')
      } else {
        setError(requestErrorMessage(requestError, 'Sign in failed.'))
      }
      return false
    } finally {
      setLoading(false)
    }
  }

  function clearError() {
    setError(null)
  }

  return { user, loading, error, login, logout, clearError }
}
