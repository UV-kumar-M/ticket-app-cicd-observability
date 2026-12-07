import type { TicketPriority } from '../../types/api'
import './common.css'

const PRIORITY_LABELS: Record<TicketPriority, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
}

export interface PriorityBadgeProps {
  priority: TicketPriority
  className?: string
}

export function PriorityBadge({ priority, className }: PriorityBadgeProps) {
  const classes = ['priority-badge', `priority-badge--${priority}`, className]
    .filter(Boolean)
    .join(' ')

  return (
    <span className={classes} data-priority={priority}>
      {PRIORITY_LABELS[priority]}
    </span>
  )
}
