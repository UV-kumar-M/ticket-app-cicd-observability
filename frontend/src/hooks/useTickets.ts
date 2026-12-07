/** Async state for the paginated ticket list shown on Screen 1. */
import { useEffect, useState } from 'react'
import { listTickets } from '../api/ticketsApi'
import type {
  Ticket,
  TicketListResponse,
  TicketPriority,
  TicketStatus,
} from '../types/api'
import { requestErrorMessage } from './requestError'

export const TICKET_PAGE_SIZE = 10

const EMPTY_TICKETS: Ticket[] = []

interface TicketsState {
  response: TicketListResponse | null
  loading: boolean
  error: string | null
}

export interface UseTicketsResult {
  tickets: Ticket[]
  total: number
  limit: number
  offset: number
  status: TicketStatus | undefined
  priority: TicketPriority | undefined
  loading: boolean
  error: string | null
  setStatus: (status: TicketStatus | undefined) => void
  setPriority: (priority: TicketPriority | undefined) => void
  goToOffset: (offset: number) => void
  refresh: () => void
}

/**
 * Owns ticket filters, server pagination, and request lifecycle. Every
 * request is cancellable, and superseded responses are ignored so stale
 * results cannot overwrite the current page.
 */
export function useTickets(enabled = true): UseTicketsResult {
  const [status, setStatusState] = useState<TicketStatus | undefined>(undefined)
  const [priority, setPriorityState] = useState<TicketPriority | undefined>(
    undefined,
  )
  const [offset, setOffset] = useState(0)
  const [reloadToken, setReloadToken] = useState(0)
  const [state, setState] = useState<TicketsState>({
    response: null,
    loading: enabled,
    error: null,
  })

  useEffect(() => {
    if (!enabled) {
      return
    }
    const controller = new AbortController()
    let active = true

    listTickets(
      { status, priority, limit: TICKET_PAGE_SIZE, offset },
      controller.signal,
    )
      .then((response) => {
        if (!active) {
          return
        }
        // If the current page disappeared (for example after a delete), step
        // back to the last page that still has results without flashing an
        // empty list.
        if (response.total > 0 && response.items.length === 0 && offset > 0) {
          const lastOffset =
            Math.max(0, Math.ceil(response.total / TICKET_PAGE_SIZE) - 1) *
            TICKET_PAGE_SIZE
          if (lastOffset < offset) {
            setState((current) => ({ ...current, loading: true }))
            setOffset(lastOffset)
            return
          }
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
            'The ticket list could not be loaded.',
          ),
        }))
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [enabled, status, priority, offset, reloadToken])

  function startRequest() {
    setState((current) => ({ ...current, loading: true, error: null }))
  }

  function setStatus(next: TicketStatus | undefined) {
    if (next === status) {
      return
    }
    startRequest()
    setStatusState(next)
    setOffset(0)
  }

  function setPriority(next: TicketPriority | undefined) {
    if (next === priority) {
      return
    }
    startRequest()
    setPriorityState(next)
    setOffset(0)
  }

  function goToOffset(next: number) {
    const target = Math.max(0, next)
    if (target === offset) {
      return
    }
    startRequest()
    setOffset(target)
  }

  function refresh() {
    startRequest()
    setReloadToken((token) => token + 1)
  }

  if (!enabled) {
    return {
      tickets: EMPTY_TICKETS,
      total: 0,
      limit: TICKET_PAGE_SIZE,
      offset: 0,
      status: undefined,
      priority: undefined,
      loading: false,
      error: null,
      setStatus,
      setPriority,
      goToOffset,
      refresh,
    }
  }

  return {
    tickets: state.response?.items ?? EMPTY_TICKETS,
    total: state.response?.total ?? 0,
    limit: TICKET_PAGE_SIZE,
    offset,
    status,
    priority,
    loading: state.loading,
    error: state.error,
    setStatus,
    setPriority,
    goToOffset,
    refresh,
  }
}
