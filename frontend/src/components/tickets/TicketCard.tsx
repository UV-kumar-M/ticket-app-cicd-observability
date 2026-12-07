import { PriorityBadge } from '../common/PriorityBadge'
import { SlaBadge } from '../common/SlaBadge'
import { StatusBadge } from '../common/StatusBadge'
import type { Ticket } from '../../types/api'

const DATE_FORMATTER = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
})

const DATE_TIME_FORMATTER = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
})

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : DATE_FORMATTER.format(date)
}

function formatDateTime(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : DATE_TIME_FORMATTER.format(date)
}

export interface TicketCardProps {
  ticket: Ticket
  reporterName?: string
  isActive?: boolean
  onSelect?: (ticket: Ticket) => void
}

/** Scannable summary row for a ticket in the master list. */
export function TicketCard({
  ticket,
  reporterName,
  isActive = false,
  onSelect,
}: TicketCardProps) {
  const titleId = `ticket-title-${ticket.id}`
  const className = isActive ? 'ticket-card ticket-card--active' : 'ticket-card'

  return (
    <article className={className} aria-labelledby={titleId}>
      <div className="ticket-card__top">
        <span className="ticket-card__id">#{ticket.id}</span>
        <StatusBadge status={ticket.status} />
        <PriorityBadge priority={ticket.priority} />
        <SlaBadge slaState={ticket.sla_state} />
      </div>

      <h3 id={titleId} className="ticket-card__title">
        <button
          type="button"
          className="ticket-card__select"
          onClick={() => onSelect?.(ticket)}
          aria-current={isActive ? 'true' : undefined}
          aria-label={`View ticket #${ticket.id}: ${ticket.title}`}
        >
          {ticket.title}
        </button>
      </h3>

      <p className="ticket-card__meta">
        <span>{reporterName ?? `User #${ticket.reporter_id}`}</span>
        <span aria-hidden="true">•</span>
        <span>
          Updated{' '}
          <time dateTime={ticket.updated_at}>
            {formatDate(ticket.updated_at)}
          </time>
        </span>
        <span aria-hidden="true">•</span>
        <span>
          Due{' '}
          <time dateTime={ticket.sla_due_at}>
            {formatDateTime(ticket.sla_due_at)}
          </time>
        </span>
      </p>
    </article>
  )
}
