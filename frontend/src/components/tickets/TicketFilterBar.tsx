import { useId } from 'react'
import type { TicketPriority, TicketStatus } from '../../types/api'

const STATUS_OPTIONS: ReadonlyArray<{ value: TicketStatus; label: string }> = [
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In Progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
]

const PRIORITY_OPTIONS: ReadonlyArray<{ value: TicketPriority; label: string }> = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'critical', label: 'Critical' },
]

function asStatus(value: string): TicketStatus | undefined {
  return STATUS_OPTIONS.find((option) => option.value === value)?.value
}

function asPriority(value: string): TicketPriority | undefined {
  return PRIORITY_OPTIONS.find((option) => option.value === value)?.value
}

export interface TicketFilterBarProps {
  status: TicketStatus | undefined
  priority: TicketPriority | undefined
  search: string
  onStatusChange: (status: TicketStatus | undefined) => void
  onPriorityChange: (priority: TicketPriority | undefined) => void
  onSearchChange: (search: string) => void
  onClear: () => void
  disabled?: boolean
}

/**
 * Compact two-row toolbar with the three list filters. The heading is
 * visually hidden so the toolbar stays tight while keeping a named region.
 */
export function TicketFilterBar({
  status,
  priority,
  search,
  onStatusChange,
  onPriorityChange,
  onSearchChange,
  onClear,
  disabled = false,
}: TicketFilterBarProps) {
  const uid = useId()
  const headingId = `${uid}-heading`
  const searchId = `${uid}-search`
  const searchHintId = `${uid}-search-hint`
  const statusId = `${uid}-status`
  const priorityId = `${uid}-priority`
  const hasFilters = Boolean(status || priority || search.trim())

  return (
    <section className="filter-bar" aria-labelledby={headingId}>
      <h2 id={headingId} className="sr-only">
        Filter tickets
      </h2>

      <div className="field filter-bar__search">
        <label htmlFor={searchId}>Search</label>
        <input
          id={searchId}
          type="search"
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder="ID, title, or description"
          aria-describedby={searchHintId}
          disabled={disabled}
        />
        <p id={searchHintId} className="sr-only">
          Searches IDs, titles, and descriptions on the current page.
        </p>
      </div>

      <div className="field">
        <label htmlFor={statusId}>Status</label>
        <select
          id={statusId}
          value={status ?? ''}
          onChange={(event) => onStatusChange(asStatus(event.target.value))}
          disabled={disabled}
        >
          <option value="">All statuses</option>
          {STATUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor={priorityId}>Priority</label>
        <select
          id={priorityId}
          value={priority ?? ''}
          onChange={(event) => onPriorityChange(asPriority(event.target.value))}
          disabled={disabled}
        >
          <option value="">All priorities</option>
          {PRIORITY_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <button
        type="button"
        className="button button--quiet filter-bar__clear"
        onClick={onClear}
        disabled={disabled || !hasFilters}
      >
        Clear
      </button>
    </section>
  )
}
