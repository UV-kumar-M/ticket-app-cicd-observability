import { EmptyState } from '../common/EmptyState'
import { ErrorBanner } from '../common/ErrorBanner'
import { LoadingState } from '../common/LoadingState'
import type { Ticket } from '../../types/api'
import { TicketCard } from './TicketCard'

export interface TicketListProps {
  tickets: Ticket[]
  total: number
  limit: number
  offset: number
  search: string
  filtersActive: boolean
  loading: boolean
  error: string | null
  reporterNames: ReadonlyMap<number, string>
  selectedTicketId: number | null
  onRetry: () => void
  onPrevious: () => void
  onNext: () => void
  onClearFilters: () => void
  onSelect: (ticket: Ticket) => void
}

export function TicketList({
  tickets,
  total,
  limit,
  offset,
  search,
  filtersActive,
  loading,
  error,
  reporterNames,
  selectedTicketId,
  onRetry,
  onPrevious,
  onNext,
  onClearFilters,
  onSelect,
}: TicketListProps) {
  // Ignore a leading # so both "11" and "#11" match ticket 11.
  const query = search.trim().replace(/^#/, '').toLocaleLowerCase()
  const visibleTickets =
    query === ''
      ? tickets
      : tickets.filter((ticket) =>
          `${String(ticket.id)} ${ticket.title} ${ticket.description}`
            .toLocaleLowerCase()
            .includes(query),
        )

  const first = tickets.length === 0 ? 0 : offset + 1
  const last = tickets.length === 0 ? offset : offset + tickets.length
  const rangeText =
    total === 0 ? 'No tickets to show' : `Showing ${first}–${last} of ${total}`
  const matchText =
    query === '' ? '' : ` · ${visibleTickets.length} matching on this page`
  const countText = loading || error ? '' : `${rangeText}${matchText}`
  const page = total === 0 ? 1 : Math.floor(offset / limit) + 1
  const pageCount = Math.max(1, Math.ceil(total / limit))

  const emptyTitle = query
    ? 'No matches on this page'
    : filtersActive
      ? 'No tickets match these filters'
      : 'No tickets yet'
  const emptyMessage = query
    ? `No ID, title, or description on this page contains “${search.trim()}”. Try another search or page.`
    : filtersActive
      ? 'Clear the filters to see all tickets.'
      : 'Create the first ticket to start tracking requests.'

  return (
    <section
      className="ticket-list"
      aria-labelledby="ticket-list-heading"
      aria-busy={loading}
    >
      <div className="ticket-list__header">
        <h2 id="ticket-list-heading">Tickets</h2>
        <p className="ticket-list__count" aria-live="polite">
          {countText}
        </p>
      </div>

      {loading && <LoadingState message="Loading tickets…" />}

      {!loading && error && (
        <ErrorBanner
          title="Could not load tickets"
          message={error}
          onRetry={onRetry}
        />
      )}

      {!loading && !error && visibleTickets.length === 0 && (
        <EmptyState
          headingLevel={3}
          title={emptyTitle}
          message={emptyMessage}
          action={
            filtersActive ? (
              <button
                type="button"
                className="button button--secondary"
                onClick={onClearFilters}
              >
                Clear filters
              </button>
            ) : undefined
          }
        />
      )}

      {!loading && !error && visibleTickets.length > 0 && (
        <ul className="ticket-list__items" aria-label="Tickets">
          {visibleTickets.map((ticket) => (
            <li key={ticket.id}>
              <TicketCard
                ticket={ticket}
                reporterName={reporterNames.get(ticket.reporter_id)}
                isActive={ticket.id === selectedTicketId}
                onSelect={onSelect}
              />
            </li>
          ))}
        </ul>
      )}

      {!loading && !error && total > 0 && (
        <footer className="ticket-list__footer">
          <p className="ticket-list__range">{rangeText}</p>
          <nav className="pagination" aria-label="Ticket pagination">
            <button
              type="button"
              className="button button--secondary"
              onClick={onPrevious}
              disabled={offset === 0}
              aria-label="Previous page of tickets"
            >
              Previous
            </button>
            <p className="pagination__status" aria-live="polite">
              Page {page} of {pageCount}
            </p>
            <button
              type="button"
              className="button button--secondary"
              onClick={onNext}
              disabled={offset + tickets.length >= total}
              aria-label="Next page of tickets"
            >
              Next
            </button>
          </nav>
        </footer>
      )}
    </section>
  )
}
