import type { SimilarTicketMatch } from '../../types/api'
import { ErrorBanner } from '../common/ErrorBanner'
import { LoadingState } from '../common/LoadingState'

interface Props {
  title?: string
  items: SimilarTicketMatch[]
  loading: boolean
  error: string | null
  hasSearched: boolean
  onSelect: (ticketId: number) => void
  onRetry?: () => void
}

function pct(similarity: number): string {
  return `${Math.round(Math.max(0, Math.min(1, similarity)) * 100)}%`
}

export function SimilarTicketsPanel({
  title = 'Similar resolved tickets',
  items,
  loading,
  error,
  hasSearched,
  onSelect,
  onRetry,
}: Props) {
  return (
    <section className="similar-panel" aria-label={title}>
      <div className="similar-panel__header">
        <div>
          <p className="similar-panel__eyebrow">Knowledge base</p>
          <h3 className="similar-panel__title">{title}</h3>
          <p className="similar-panel__hint">Resolved tickets that may already answer this issue.</p>
        </div>
      </div>

      {loading && <LoadingState message="Searching similar tickets…" />}
      {!loading && error && (
        <ErrorBanner
          title="Could not load similar tickets"
          message={error}
          onRetry={onRetry}
          retryLabel="Retry search"
        />
      )}
      {!loading && !error && hasSearched && items.length === 0 && (
        <p className="similar-panel__empty" role="status">No similar resolved tickets found yet.</p>
      )}
      {!loading && !error && items.length > 0 && (
        <ul className="similar-panel__list">
          {items.map((item) => (
            <li key={item.ticket_id} className="similar-panel__item">
              <div className="similar-panel__item-top">
                <span className="similar-panel__score" aria-label={`Similarity ${pct(item.similarity)}`}>{pct(item.similarity)}</span>
                <div className="similar-panel__meta">
                  <p className="similar-panel__item-title">#{item.ticket_id} · {item.title}</p>
                  <p className="similar-panel__badges">
                    <span className="similar-panel__badge">{item.category}</span>
                    <span className="similar-panel__badge similar-panel__badge--muted">{item.status}</span>
                  </p>
                </div>
              </div>
              <p className="similar-panel__snippet">{item.resolution_snippet}</p>
              {item.navigable ? (
                <button
                  type="button"
                  className="button button--secondary similar-panel__open"
                  onClick={() => onSelect(item.ticket_id)}
                >
                  Open ticket
                </button>
              ) : (
                <p className="similar-panel__restricted" role="note">
                  Read-only match from another requester. You do not have access to open this ticket.
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
