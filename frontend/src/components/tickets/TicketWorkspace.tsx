import { useEffect, useRef, useState } from 'react'
import type { Ticket, User } from '../../types/api'
import { useSlaSummary } from '../../hooks/useSlaSummary'
import { useTickets } from '../../hooks/useTickets'
import { useUsers } from '../../hooks/useUsers'
import { AppHeader } from '../common/AppHeader'
import { ErrorBanner } from '../common/ErrorBanner'
import { SlaSummaryBar } from '../common/SlaSummaryBar'
import { SupportAssistantPanel } from '../ai/SupportAssistantPanel'
import { CreateTicketForm } from './CreateTicketForm'
import { TicketDetailView } from './TicketDetailView'
import { TicketFilterBar } from './TicketFilterBar'
import { TicketList } from './TicketList'

export interface TicketWorkspaceProps {
  user: User
  onLogout: () => void
}

export function TicketWorkspace({ user, onLogout }: TicketWorkspaceProps) {
  const [search, setSearch] = useState('')
  const [selectedTicketId, setSelectedTicketId] = useState<number | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [assistantOpen, setAssistantOpen] = useState(false)
  const {
    tickets, total, limit, offset, status, priority, loading, error,
    setStatus, setPriority, goToOffset, refresh,
  } = useTickets(true)
  const { users, loading: usersLoading, error: usersError, refresh: refreshUsers } = useUsers(true, user.role)
  const { summary, loading: summaryLoading, error: summaryError, refresh: refreshSummary } = useSlaSummary(true)
  const userClosedDetail = useRef(false)

  useEffect(() => {
    const firstTicket = tickets[0]
    if (selectedTicketId === null && !loading && !error && firstTicket && !userClosedDetail.current) {
      setSelectedTicketId(firstTicket.id)
    }
  }, [selectedTicketId, loading, error, tickets])

  const reporterNames = new Map(users.map((entry) => [entry.id, entry.name]))
  reporterNames.set(user.id, user.name)
  const filtersActive = Boolean(status || priority || search.trim())
  const ticketCount = loading ? 'Loading tickets…' : `${total} ${total === 1 ? 'ticket' : 'tickets'}${filtersActive ? ' matching filters' : ''}`

  function clearFilters() {
    setStatus(undefined)
    setPriority(undefined)
    setSearch('')
  }

  function updateSelection(id: number | null, closed = false) {
    userClosedDetail.current = closed
    setSelectedTicketId(id)
  }

  function refreshData() {
    refresh()
    refreshSummary()
  }

  function handleCreated(ticket: Ticket) {
    setCreateOpen(false)
    updateSelection(ticket.id)
    refreshData()
  }

  function handleDeleted() {
    updateSelection(null)
    refreshData()
  }

  return (
    <>
      <AppHeader
        countText={ticketCount}
        userLabel={`${user.name} (${user.role})`}
        onNewTicket={() => setCreateOpen(true)}
        onOpenAssistant={() => setAssistantOpen((v) => !v)}
        onLogout={onLogout}
      />
      <main className="workspace">
        <aside className="workspace__master" aria-label="Tickets and filters">
          <SlaSummaryBar summary={summary} loading={summaryLoading} error={summaryError} onRetry={refreshSummary} />
          <TicketFilterBar
            status={status}
            priority={priority}
            search={search}
            onStatusChange={setStatus}
            onPriorityChange={setPriority}
            onSearchChange={setSearch}
            onClear={clearFilters}
            disabled={loading}
          />
          {!usersLoading && usersError && (
            <ErrorBanner title="Could not load users" message={usersError} onRetry={refreshUsers} retryLabel="Retry users" />
          )}
          <TicketList
            tickets={tickets}
            total={total}
            limit={limit}
            offset={offset}
            search={search}
            filtersActive={filtersActive}
            loading={loading}
            error={error}
            reporterNames={reporterNames}
            selectedTicketId={selectedTicketId}
            onRetry={refresh}
            onPrevious={() => goToOffset(offset - limit)}
            onNext={() => goToOffset(offset + limit)}
            onClearFilters={clearFilters}
            onSelect={(ticket) => updateSelection(ticket.id)}
          />
        </aside>
        <section className="workspace__detail" aria-label="Selected ticket">
          <TicketDetailView
            key={selectedTicketId ?? 'empty'}
            ticketId={selectedTicketId}
            users={users}
            usersLoading={usersLoading}
            usersError={usersError}
            onRefreshUsers={refreshUsers}
            onClose={() => updateSelection(null, true)}
            onDeleted={handleDeleted}
            onTicketChanged={refreshData}
            onOpenTicket={(ticketId) => updateSelection(ticketId)}
          />
        </section>
      </main>
      <SupportAssistantPanel open={assistantOpen} onClose={() => setAssistantOpen(false)} />
      {!assistantOpen && (
        <button
          type="button"
          className="assistant-launcher"
          onClick={() => setAssistantOpen(true)}
          aria-label="Open Support Assistant"
        >
          <span aria-hidden="true" className="assistant-launcher__icon">✦</span>
          <span>Support Assistant</span>
        </button>
      )}
      {createOpen && (
        <CreateTicketForm
          onClose={() => setCreateOpen(false)}
          onCreated={handleCreated}
          onOpenTicket={(ticketId) => {
            setCreateOpen(false)
            updateSelection(ticketId)
          }}
        />
      )}
    </>
  )
}
