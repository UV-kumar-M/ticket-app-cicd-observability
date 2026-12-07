/** Async state and mutations for the ticket detail screen. */
import { useEffect, useState } from 'react'
import { deleteTicket, getTicket, updateTicket } from '../api/ticketsApi'
import type { TicketDetail, TicketStatus } from '../types/api'
import { requestErrorMessage } from './requestError'

interface DetailState {
  ticket: TicketDetail | null
  loading: boolean
  error: string | null
}

export interface UseTicketDetailResult {
  ticket: TicketDetail | null
  loading: boolean
  error: string | null
  refresh: () => void
  statusUpdating: boolean
  statusError: string | null
  changeStatus: (status: TicketStatus) => Promise<boolean>
  deleting: boolean
  deleteError: string | null
  deleteCurrent: () => Promise<boolean>
}

/**
 * Loads one ticket (with reporter and comments) and exposes the PATCH/DELETE
 * actions. Status changes are optimistic and roll back on failure.
 */
export function useTicketDetail(
  ticketId: number | null,
): UseTicketDetailResult {
  const [reloadToken, setReloadToken] = useState(0)
  const [state, setState] = useState<DetailState>(() => ({
    ticket: null,
    loading: ticketId !== null,
    error: null,
  }))
  const [statusUpdating, setStatusUpdating] = useState(false)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  useEffect(() => {
    if (ticketId === null) {
      return
    }

    const controller = new AbortController()
    let active = true

    getTicket(ticketId, controller.signal)
      .then((ticket) => {
        if (active) {
          setState({ ticket, loading: false, error: null })
        }
      })
      .catch((requestError: unknown) => {
        if (!active || controller.signal.aborted) {
          return
        }
        setState({
          ticket: null,
          loading: false,
          error: requestErrorMessage(
            requestError,
            'The ticket could not be loaded.',
          ),
        })
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [ticketId, reloadToken])

  function refresh() {
    setState((current) => ({ ...current, loading: true, error: null }))
    setReloadToken((token) => token + 1)
  }

  async function changeStatus(next: TicketStatus): Promise<boolean> {
    if (ticketId === null || !state.ticket || state.ticket.status === next) {
      return false
    }

    const previous = state.ticket
    setStatusUpdating(true)
    setStatusError(null)
    setState((current) =>
      current.ticket
        ? { ...current, ticket: { ...current.ticket, status: next } }
        : current,
    )

    try {
      const updated = await updateTicket(ticketId, { status: next })
      setState((current) =>
        current.ticket && current.ticket.id === ticketId
          ? { ...current, ticket: { ...current.ticket, ...updated } }
          : current,
      )
      return true
    } catch (requestError: unknown) {
      setState((current) =>
        current.ticket && current.ticket.id === previous.id
          ? { ...current, ticket: previous }
          : current,
      )
      setStatusError(
        requestErrorMessage(requestError, 'The status could not be updated.'),
      )
      return false
    } finally {
      setStatusUpdating(false)
    }
  }

  async function deleteCurrent(): Promise<boolean> {
    if (ticketId === null) {
      return false
    }

    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteTicket(ticketId)
      return true
    } catch (requestError: unknown) {
      setDeleteError(
        requestErrorMessage(requestError, 'The ticket could not be deleted.'),
      )
      return false
    } finally {
      setDeleting(false)
    }
  }

  const ticket =
    ticketId !== null && state.ticket?.id === ticketId ? state.ticket : null
  const loading =
    ticketId !== null &&
    state.error === null &&
    (state.loading || ticket === null)

  return {
    ticket,
    loading,
    error: state.error,
    refresh,
    statusUpdating,
    statusError,
    changeStatus,
    deleting,
    deleteError,
    deleteCurrent,
  }
}
