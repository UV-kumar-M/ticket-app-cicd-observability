import { useEffect, useState } from 'react'
import { getSlaSummary } from '../api/ticketsApi'
import type { SlaSummary } from '../types/api'
import { requestErrorMessage } from './requestError'

interface SlaSummaryState {
  summary: SlaSummary | null
  loading: boolean
  error: string | null
}

export interface UseSlaSummaryResult {
  summary: SlaSummary | null
  loading: boolean
  error: string | null
  refresh: () => void
}

export function useSlaSummary(enabled: boolean): UseSlaSummaryResult {
  const [reloadToken, setReloadToken] = useState(0)
  const [state, setState] = useState<SlaSummaryState>({
    summary: null,
    loading: enabled,
    error: null,
  })

  useEffect(() => {
    if (!enabled) {
      return
    }
    const controller = new AbortController()
    let active = true

    getSlaSummary(controller.signal)
      .then((summary) => {
        if (!active) return
        setState({ summary, loading: false, error: null })
      })
      .catch((requestError: unknown) => {
        if (!active || controller.signal.aborted) return
        setState((current) => ({
          ...current,
          loading: false,
          error: requestErrorMessage(requestError, 'The SLA summary could not be loaded.'),
        }))
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [enabled, reloadToken])

  function refresh() {
    setState((current) => ({ ...current, loading: true, error: null }))
    setReloadToken((token) => token + 1)
  }

  if (!enabled) {
    return { summary: null, loading: false, error: null, refresh }
  }

  return { ...state, refresh }
}
