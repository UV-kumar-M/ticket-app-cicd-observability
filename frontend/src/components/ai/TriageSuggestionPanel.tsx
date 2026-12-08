import type { TriageSuggestion } from '../../types/api'

interface Props {
  suggestion: TriageSuggestion | null
  loading: boolean
  error: string | null
  onSuggest: () => void
  onApply: () => void
  onClear: () => void
  disabled: boolean
}

export function TriageSuggestionPanel({ suggestion, loading, error, onSuggest, onApply, onClear, disabled }: Props) {
  return (
    <div className="triage-panel" aria-label="AI triage suggestion">
      <div className="triage-panel__header">
        <div>
          <p className="triage-panel__eyebrow">AI triage</p>
          <p className="triage-panel__hint">Suggests category, priority, and a draft reply. Review before applying.</p>
        </div>
        <div className="triage-panel__actions">
          <button type="button" className="button button--secondary" onClick={onSuggest} disabled={disabled || loading}>
            {loading ? 'Suggesting...' : 'AI Suggest Triage'}
          </button>
          {suggestion && (
            <>
              <button type="button" className="button button--secondary" onClick={onApply} disabled={loading}>Apply suggestion</button>
              <button type="button" className="button button--secondary" onClick={onClear} disabled={loading}>Clear</button>
            </>
          )}
        </div>
      </div>
      <div aria-live="polite" className="triage-panel__status">
        {error && <p className="field__error" role="alert">{error}</p>}
        {suggestion && !error && (
          <div className="triage-panel__meta">
            <p><strong>Source:</strong> {suggestion.source}</p>
            <p><strong>Category:</strong> {suggestion.category} • <strong>Priority:</strong> {suggestion.priority}</p>
            <p><strong>Suggested reply:</strong> {suggestion.suggested_reply}</p>
          </div>
        )}
      </div>
    </div>
  )
}
