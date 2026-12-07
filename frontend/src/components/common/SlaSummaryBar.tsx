import type { SlaSummary } from '../../types/api'
import './common.css'

export interface SlaSummaryBarProps {
  summary: SlaSummary | null
  loading: boolean
  error: string | null
  onRetry: () => void
}

export function SlaSummaryBar({ summary, loading, error, onRetry }: SlaSummaryBarProps) {
  return (
    <section className="sla-summary" aria-labelledby="sla-summary-heading">
      <div className="sla-summary__header">
        <h2 id="sla-summary-heading">SLA summary</h2>
        <p className="sla-summary__subtitle">Counts for your visible tickets.</p>
      </div>

      {loading && !summary && <p className="sla-summary__status" role="status">Loading SLA summary…</p>}

      {!loading && error && !summary && (
        <div className="sla-summary__error" role="alert">
          <p>{error}</p>
          <button type="button" className="button button--secondary" onClick={onRetry}>Retry summary</button>
        </div>
      )}

      {summary && (
        <dl className="sla-summary__grid" aria-label="SLA counts">
          <div className="sla-summary__item">
            <dt>Total</dt>
            <dd>{summary.total}</dd>
          </div>
          <div className="sla-summary__item sla-summary__item--overdue">
            <dt>Overdue</dt>
            <dd>{summary.overdue}</dd>
          </div>
          <div className="sla-summary__item sla-summary__item--due-soon">
            <dt>Due soon</dt>
            <dd>{summary.due_soon}</dd>
          </div>
          <div className="sla-summary__item sla-summary__item--on-track">
            <dt>On track</dt>
            <dd>{summary.on_track}</dd>
          </div>
        </dl>
      )}

      {summary && (loading || error) && (
        <p className="sla-summary__status" role="status">
          {loading ? 'Refreshing SLA summary…' : error}
        </p>
      )}
    </section>
  )
}
