import type { TicketStatus } from '../../types/api'
import './common.css'

const STATUS_LABELS: Record<TicketStatus, string> = {
  open: 'Open',
  in_progress: 'In Progress',
  resolved: 'Resolved',
  closed: 'Closed',
}

export interface StatusBadgeProps {
  status: TicketStatus
  className?: string
}

export function StatusBadge({ status, className }: StatusBadgeProps) {
  const classes = ['status-badge', `status-badge--${status}`, className]
    .filter(Boolean)
    .join(' ')

  return (
    <span className={classes} data-status={status}>
      {STATUS_LABELS[status]}
    </span>
  )
}
