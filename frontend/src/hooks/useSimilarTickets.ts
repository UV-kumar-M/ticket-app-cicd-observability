/** Debounced, abortable similar-ticket search hook. */
import { useEffect, useRef, useState } from 'react'
import { findSimilarTickets } from '../api/kbApi'
import type { SimilarTicketMatch } from '../types/api'
import { requestErrorMessage } from './requestError'

const MIN_TITLE = 3
const MIN_DESCRIPTION = 10
const DEBOUNCE_MS = 450

export interface UseSimilarTicketsOptions {
  title: string
  description: string
  excludeTicketId?: number | null
  enabled?: boolean
}

export interface UseSimilarTicketsResult {
  items: SimilarTicketMatch[]
  loading: boolean
  error: string | null
  hasSearched: boolean
  refresh: () => void
}

export function useSimilarTickets({
  title,
  description,
  excludeTicketId = null,
  enabled = true,
}: UseSimilarTicketsOptions): UseSimilarTicketsResult {
  const [items, setItems] = useState<SimilarTicketMatch[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [hasSearched, setHasSearched] = useState(false)
  const [refreshToken, setRefreshToken] = useState(0)
  const requestIdRef = useRef(0)

  const query = `${title.trim()} ${description.trim()}`.trim()
  const eligible =
    enabled && (title.trim().length >= MIN_TITLE || description.trim().length >= MIN_DESCRIPTION) && query.length >= MIN_TITLE

  useEffect(() => {
    if (!eligible) {
      requestIdRef.current += 1
      return
    }

    const controller = new AbortController()
    const requestId = ++requestIdRef.current
    const timer = window.setTimeout(async () => {
      setLoading(true)
      setError(null)
      try {
        const response = await findSimilarTickets(
          { query, exclude_ticket_id: excludeTicketId ?? undefined },
          controller.signal,
        )
        if (controller.signal.aborted || requestId !== requestIdRef.current) return
        setItems(response.items ?? [])
        setHasSearched(true)
      } catch (requestError: unknown) {
        if (controller.signal.aborted || requestId !== requestIdRef.current) return
        setItems([])
        setError(requestErrorMessage(requestError, 'Similar tickets could not be loaded.'))
        setHasSearched(true)
      } finally {
        if (!controller.signal.aborted && requestId === requestIdRef.current) {
          setLoading(false)
        }
      }
    }, DEBOUNCE_MS)

    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [eligible, query, excludeTicketId, refreshToken])

  function refresh() {
    setRefreshToken((t) => t + 1)
  }

  const visibleItems = eligible ? items : []
  const visibleLoading = eligible ? loading : false
  const visibleError = eligible ? error : null
  const visibleHasSearched = eligible ? hasSearched : false

  return { items: visibleItems, loading: visibleLoading, error: visibleError, hasSearched: visibleHasSearched, refresh }
}
