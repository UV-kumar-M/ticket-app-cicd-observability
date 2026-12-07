import type { SlaState } from '../../types/api'
import './common.css'

const SLA_LABELS: Record<SlaState, string> = {
  overdue: 'Overdue',
  due_soon: 'Due soon',
  on_track: 'On track',
}

export interface SlaBadgeProps {
  slaState: SlaState
  className?: string
}

export function SlaBadge({ slaState, className }: SlaBadgeProps) {
  const classes = ['sla-badge', `sla-badge--${slaState}`, className]
    .filter(Boolean)
    .join(' ')

  return (
    <span className={classes} data-sla-state={slaState} aria-label={`SLA ${SLA_LABELS[slaState]}`}>
      {SLA_LABELS[slaState]}
    </span>
  )
}
