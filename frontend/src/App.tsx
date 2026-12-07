import { useEffect, useRef, useState } from 'react'
import { AppHeader } from './components/common/AppHeader'
import { ErrorBanner } from './components/common/ErrorBanner'
import { CreateTicketForm } from './components/tickets/CreateTicketForm'
import { TicketDetailView } from './components/tickets/TicketDetailView'
import { TicketFilterBar } from './components/tickets/TicketFilterBar'
import { TicketList } from './components/tickets/TicketList'
import { useTickets } from './hooks/useTickets'
import { useUsers } from './hooks/useUsers'
import type { Ticket } from './types/api'
import './App.css'

function App() {
  const [search, setSearch] = useState('')
  const [selectedTicketId, setSelectedTicketId] = useState<number | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const {
    tickets, total, limit, offset, status, priority, loading, error,
    setStatus, setPriority, goToOffset, refresh,
  } = useTickets()
  const { users, loading: usersLoading, error: usersError, refresh: refreshUsers } = useUsers()
  const userClosedDetail = useRef(false)

  useEffect(() => {
    const firstTicket = tickets[0]
    if (selectedTicketId === null && !loading && !error && firstTicket && !userClosedDetail.current) {
      setSelectedTicketId(firstTicket.id)
    }
  }, [selectedTicketId, loading, error, tickets])

  const reporterNames = new Map(users.map((user) => [user.id, user.name]))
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

  function handleCreated(ticket: Ticket) {
    setCreateOpen(false)
    updateSelection(ticket.id)
    refresh()
  }

  function handleDeleted() {
    updateSelection(null)
    refresh()
  }

  return (
    <div className="app">
      <AppHeader countText={ticketCount} onNewTicket={() => setCreateOpen(true)} />
      <main className="workspace">
        <aside className="workspace__master" aria-label="Tickets and filters">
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
            <ErrorBanner
              title="Could not load users"
              message={usersError}
              onRetry={refreshUsers}
              retryLabel="Retry users"
            />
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
            onTicketChanged={refresh}
          />
        </section>
      </main>
      {createOpen && (
        <CreateTicketForm
          users={users}
          usersLoading={usersLoading}
          usersError={usersError}
          onRefreshUsers={refreshUsers}
          onClose={() => setCreateOpen(false)}
          onCreated={handleCreated}
        />
      )}
    </div>
  )
}

export default App
