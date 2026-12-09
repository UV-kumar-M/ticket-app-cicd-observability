import { useId, useState } from 'react'
import type { TicketStatus, User } from '../../types/api'
import { EmptyState } from '../common/EmptyState'
import { ErrorBanner } from '../common/ErrorBanner'
import { LoadingState } from '../common/LoadingState'
import { PriorityBadge } from '../common/PriorityBadge'
import { SlaBadge } from '../common/SlaBadge'
import { StatusBadge } from '../common/StatusBadge'
import { useTicketDetail } from '../../hooks/useTicketDetail'
import { useSimilarTickets } from '../../hooks/useSimilarTickets'
import { SimilarTicketsPanel } from '../ai/SimilarTicketsPanel'
import { CommentForm } from './CommentForm'
import { CommentList } from './CommentList'

const STATUS_OPTIONS: ReadonlyArray<{ value: TicketStatus; label: string }> = [
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
]

const DATE_TIME_FORMATTER = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
})

function formatDateTime(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : DATE_TIME_FORMATTER.format(date)
}

function asStatus(value: string): TicketStatus | undefined {
  return STATUS_OPTIONS.find((option) => option.value === value)?.value
}

export interface TicketDetailViewProps {
  ticketId: number | null
  users: User[]
  usersLoading: boolean
  usersError: string | null
  onRefreshUsers: () => void
  onClose: () => void
  onDeleted: () => void
  onTicketChanged: () => void
  onOpenTicket?: (ticketId: number) => void
}

export function TicketDetailView({
  ticketId,
  users,
  usersLoading,
  usersError,
  onRefreshUsers,
  onClose,
  onDeleted,
  onTicketChanged,
  onOpenTicket,
}: TicketDetailViewProps) {
  const uid = useId()
  const headingId = `${uid}-heading`
  const titleId = `${uid}-title`
  const statusFieldId = `${uid}-status`
  const deleteHeadingId = `${uid}-delete-heading`

  const {
    ticket,
    loading,
    error,
    refresh,
    statusUpdating,
    statusError,
    changeStatus,
    deleting,
    deleteError,
    deleteCurrent,
  } = useTicketDetail(ticketId)

  const [confirmingDelete, setConfirmingDelete] = useState(false)

  const authorNames = new Map(users.map((user) => [user.id, user.name]))
  const similar = useSimilarTickets({
    title: ticket?.title ?? '',
    description: ticket?.description ?? '',
    excludeTicketId: ticket?.id ?? null,
    enabled: Boolean(ticket),
  })

  async function handleStatusChange(next: TicketStatus | undefined) {
    if (!ticket || !next || next === ticket.status) {
      return
    }
    const updated = await changeStatus(next)
    if (updated) {
      onTicketChanged()
    }
  }

  async function handleDelete() {
    const deleted = await deleteCurrent()
    if (deleted) {
      onDeleted()
    }
  }

  if (ticketId === null) {
    return (
      <section className="ticket-detail ticket-detail--empty">
        <EmptyState
          headingLevel={2}
          title="No ticket selected"
          message="Choose a ticket from the list to see its details, update the status, and add comments."
        />
      </section>
    )
  }

  return (
    <section
      className="ticket-detail"
      aria-labelledby={headingId}
      aria-busy={loading}
    >
      <div className="ticket-detail__top">
        <h2 id={headingId} className="ticket-detail__eyebrow">
          Ticket details
        </h2>
        <button
          type="button"
          className="button button--quiet"
          onClick={onClose}
        >
          Close
        </button>
      </div>

      <p className="sr-only" role="status" aria-live="polite">
        {loading
          ? 'Loading ticket details.'
          : statusUpdating
            ? 'Updating ticket status.'
            : deleting
              ? 'Deleting ticket.'
              : ''}
      </p>

      {loading && !ticket && <LoadingState message="Loading ticket…" />}

      {!ticket && error && (
        <ErrorBanner
          title="Could not load ticket"
          message={error}
          onRetry={refresh}
        />
      )}

      {ticket && (
        <>
          <article className="ticket-detail__panel" aria-labelledby={titleId}>
            <div className="ticket-detail__header">
              <div>
                <p className="ticket-detail__id">Ticket #{ticket.id}</p>
                <h3 id={titleId}>{ticket.title}</h3>
              </div>
              <div className="ticket-detail__badges">
                <StatusBadge status={ticket.status} />
                <PriorityBadge priority={ticket.priority} />
                <SlaBadge slaState={ticket.sla_state} />
              </div>
            </div>

            <p className="ticket-detail__description">{ticket.description}</p>

            <dl className="ticket-detail__meta">
              <div className="ticket-detail__meta-item--wide">
                <dt>Reporter</dt>
                <dd>
                  <span className="reporter">
                    <span className="reporter__name">
                      {ticket.reporter.name}
                    </span>
                    <a
                      className="reporter__email"
                      href={`mailto:${ticket.reporter.email}`}
                    >
                      {ticket.reporter.email}
                    </a>
                    <span className="reporter__role">
                      {ticket.reporter.role}
                    </span>
                  </span>
                </dd>
              </div>
              <div>
                <dt>Created</dt>
                <dd>
                  <time dateTime={ticket.created_at}>
                    {formatDateTime(ticket.created_at)}
                  </time>
                </dd>
              </div>
              <div>
                <dt>Updated</dt>
                <dd>
                  <time dateTime={ticket.updated_at}>
                    {formatDateTime(ticket.updated_at)}
                  </time>
                </dd>
              </div>
              <div>
                <dt>SLA due</dt>
                <dd>
                  <time dateTime={ticket.sla_due_at}>
                    {formatDateTime(ticket.sla_due_at)}
                  </time>
                </dd>
              </div>
            </dl>
          </article>

          {loading && (
            <p className="ticket-detail__hint" role="status" aria-live="polite">
              Refreshing ticket…
            </p>
          )}

          <section className="ticket-detail__section" aria-labelledby={`${uid}-status-heading`}>
            <h3 id={`${uid}-status-heading`}>Status</h3>
            <div className="ticket-detail__status-form">
              <div className="field">
                <label htmlFor={statusFieldId}>Ticket status</label>
                <select
                  id={statusFieldId}
                  value={ticket.status}
                  onChange={(event) =>
                    handleStatusChange(asStatus(event.target.value))
                  }
                  disabled={statusUpdating || loading}
                >
                  {STATUS_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
              {statusUpdating && (
                <p className="ticket-detail__hint" aria-live="polite">
                  Saving…
                </p>
              )}
            </div>
            {statusError && (
              <ErrorBanner
                title="Could not update status"
                message={statusError}
              />
            )}
          </section>

          <section
            className="ticket-detail__section ticket-detail__danger"
            aria-labelledby={deleteHeadingId}
          >
            <h3 id={deleteHeadingId}>Delete ticket</h3>
            {confirmingDelete ? (
              <div
                className="ticket-detail__confirm"
                role="group"
                aria-label="Confirm ticket deletion"
              >
                <p aria-live="polite">
                  Delete this ticket and all its comments? This cannot be
                  undone.
                </p>
                <div className="ticket-detail__confirm-actions">
                  <button
                    type="button"
                    className="button button--danger"
                    onClick={handleDelete}
                    disabled={deleting}
                  >
                    {deleting ? 'Deleting…' : 'Yes, delete ticket'}
                  </button>
                  <button
                    type="button"
                    className="button button--secondary"
                    onClick={() => setConfirmingDelete(false)}
                    disabled={deleting}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                className="button button--danger"
                onClick={() => setConfirmingDelete(true)}
              >
                Delete ticket
              </button>
            )}
            {deleteError && (
              <ErrorBanner
                title="Could not delete ticket"
                message={deleteError}
              />
            )}
          </section>

          <SimilarTicketsPanel
            title="Similar resolved tickets"
            items={similar.items}
            loading={similar.loading}
            error={similar.error}
            hasSearched={similar.hasSearched}
            onRetry={similar.refresh}
            onSelect={(id) => onOpenTicket?.(id)}
          />

          <CommentList comments={ticket.comments} authorNames={authorNames} />

          {usersLoading && (
            <p className="ticket-detail__hint" role="status">
              Loading users…
            </p>
          )}
          {!usersLoading && usersError && (
            <ErrorBanner
              title="Could not load users"
              message={usersError}
              onRetry={onRefreshUsers}
              retryLabel="Retry users"
            />
          )}

          <CommentForm ticketId={ticket.id} onCreated={refresh} />
        </>
      )}
    </section>
  )
}
