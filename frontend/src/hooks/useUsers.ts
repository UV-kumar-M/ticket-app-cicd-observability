/** User list used to resolve reporter names in ticket cards and future forms. */
import { useEffect, useState } from 'react'
import { listUsers } from '../api/usersApi'
import type { User, UserListResponse } from '../types/api'
import { requestErrorMessage } from './requestError'

const USER_PAGE_SIZE = 100

const EMPTY_USERS: User[] = []

interface UsersState {
  response: UserListResponse | null
  loading: boolean
  error: string | null
}

export interface UseUsersResult {
  users: User[]
  total: number
  loading: boolean
  error: string | null
  refresh: () => void
}

/** Loads the largest user page the API allows, with abortable cleanup. */
export function useUsers(enabled: boolean, role: 'employee' | 'agent' | null): UseUsersResult {
  const [reloadToken, setReloadToken] = useState(0)
  const [state, setState] = useState<UsersState>({
    response: null,
    loading: enabled && role === 'agent',
    error: null,
  })

  useEffect(() => {
    if (!enabled || role !== 'agent') {
      return
    }

    const controller = new AbortController()
    let active = true

    listUsers({ limit: USER_PAGE_SIZE, offset: 0 }, controller.signal)
      .then((response) => {
        if (!active) {
          return
        }
        setState({ response, loading: false, error: null })
      })
      .catch((requestError: unknown) => {
        if (!active || controller.signal.aborted) {
          return
        }
        setState((current) => ({
          ...current,
          loading: false,
          error: requestErrorMessage(
            requestError,
            'The user list could not be loaded.',
          ),
        }))
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [enabled, role, reloadToken])

  function refresh() {
    setState((current) => ({ ...current, loading: true, error: null }))
    setReloadToken((token) => token + 1)
  }

  if (!enabled || role !== 'agent') {
    return { users: EMPTY_USERS, total: 0, loading: false, error: null, refresh }
  }

  return {
    users: state.response?.items ?? EMPTY_USERS,
    total: state.response?.total ?? 0,
    loading: state.loading,
    error: state.error,
    refresh,
  }
}
