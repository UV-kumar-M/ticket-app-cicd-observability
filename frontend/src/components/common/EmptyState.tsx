import type { ReactNode } from 'react'
import './common.css'

export interface EmptyStateProps {
  title?: string
  message?: string
  action?: ReactNode
  /** Keeps the surrounding document outline valid (defaults to `2`). */
  headingLevel?: 2 | 3
}

export function EmptyState({
  title = 'No results',
  message,
  action,
  headingLevel = 2,
}: EmptyStateProps) {
  const Heading = headingLevel === 3 ? 'h3' : 'h2'

  return (
    <section className="empty-state" aria-live="polite">
      <Heading className="empty-state__title">{title}</Heading>
      {message && <p className="empty-state__message">{message}</p>}
      {action && <div className="empty-state__action">{action}</div>}
    </section>
  )
}
