import { useCallback, useEffect, useRef, useState } from 'react'
import { requestTriage } from '../api/aiApi'
import { isApiError } from '../api/client'
import type { TriageRequest, TriageSuggestion } from '../types/api'

export function useTriageSuggestion() {
  const [suggestion, setSuggestion] = useState<TriageSuggestion | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const controllerRef = useRef<AbortController | null>(null)
  const requestIdRef = useRef(0)

  const cancel = useCallback(() => {
    controllerRef.current?.abort()
    controllerRef.current = null
    setLoading(false)
  }, [])

  const clear = useCallback(() => {
    requestIdRef.current += 1
    cancel()
    setSuggestion(null)
    setError(null)
  }, [cancel])

  const suggest = useCallback(async (input: TriageRequest) => {
    requestIdRef.current += 1
    const requestId = requestIdRef.current
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setLoading(true)
    setError(null)
    try {
      const result = await requestTriage(input, controller.signal)
      if (requestId !== requestIdRef.current) return
      setSuggestion(result)
    } catch (err) {
      if (controller.signal.aborted || requestId !== requestIdRef.current) return
      setSuggestion(null)
      setError(isApiError(err) ? err.message : 'Could not get an AI suggestion.')
    } finally {
      if (requestId === requestIdRef.current) {
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => () => controllerRef.current?.abort(), [])

  return { suggestion, loading, error, suggest, clear, cancel }
}
