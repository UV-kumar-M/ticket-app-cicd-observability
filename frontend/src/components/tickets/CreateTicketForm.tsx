import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createTicket } from '../../api/ticketsApi'
import { isApiError } from '../../api/client'
import type { Ticket, TicketCategory, TicketCreateInput, TicketPriority } from '../../types/api'
import { ErrorBanner } from '../common/ErrorBanner'
import { TriageSuggestionPanel } from '../ai/TriageSuggestionPanel'
import { SimilarTicketsPanel } from '../ai/SimilarTicketsPanel'
import { useTriageSuggestion } from '../../hooks/useTriageSuggestion'
import { useSimilarTickets } from '../../hooks/useSimilarTickets'

const PRIORITY_OPTIONS: ReadonlyArray<{ value: TicketPriority; label: string }> = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'critical', label: 'Critical' },
]

const CATEGORY_OPTIONS: ReadonlyArray<{ value: TicketCategory; label: string }> = [
  { value: 'general', label: 'General' },
  { value: 'it', label: 'IT' },
  { value: 'access', label: 'Access' },
  { value: 'billing', label: 'Billing' },
  { value: 'hr', label: 'HR' },
  { value: 'facilities', label: 'Facilities' },
]

const FIELD_NAMES = ['title', 'description', 'priority', 'category', 'suggested_reply'] as const

type FieldName = (typeof FIELD_NAMES)[number]
type FieldErrors = Partial<Record<FieldName, string>>

export interface CreateTicketFormProps {
  onClose: () => void
  onCreated: (ticket: Ticket) => void
  onOpenTicket?: (ticketId: number) => void
}

interface FormState {
  title: string
  description: string
  priority: TicketPriority
  category: TicketCategory
  suggestedReply: string
}

const INITIAL_STATE: FormState = {
  title: '',
  description: '',
  priority: 'medium',
  category: 'general',
  suggestedReply: '',
}

function validate(values: FormState): FieldErrors {
  const errors: FieldErrors = {}
  const title = values.title.trim()
  if (title.length < 3) {
    errors.title = 'Title must be at least 3 characters.'
  } else if (title.length > 120) {
    errors.title = 'Title must be 120 characters or fewer.'
  }

  const description = values.description.trim()
  if (description.length < 1) {
    errors.description = 'Description is required.'
  } else if (description.length > 2000) {
    errors.description = 'Description must be 2000 characters or fewer.'
  }

  if (!PRIORITY_OPTIONS.some((option) => option.value === values.priority)) {
    errors.priority = 'Priority is required.'
  }
  if (!CATEGORY_OPTIONS.some((option) => option.value === values.category)) {
    errors.category = 'Category is required.'
  }
  if (values.suggestedReply.length > 2000) {
    errors.suggested_reply = 'Suggested reply must be 2000 characters or fewer.'
  }
  return errors
}

function serverFieldName(field: string): FieldName | null {
  const last = field.split('.').pop() ?? ''
  return (FIELD_NAMES as readonly string[]).includes(last)
    ? (last as FieldName)
    : null
}

export function CreateTicketForm({ onClose, onCreated, onOpenTicket }: CreateTicketFormProps) {
  const uid = useId()
  const formId = `${uid}-form`
  const headingId = `${uid}-heading`
  const descriptionHintId = `${uid}-description-hint`
  const titleId = `${uid}-title`
  const descriptionId = `${uid}-description`
  const priorityId = `${uid}-priority`
  const categoryId = `${uid}-category`
  const suggestedReplyId = `${uid}-suggested-reply`
  const titleErrorId = `${uid}-title-error`
  const descriptionErrorId = `${uid}-description-error`
  const priorityErrorId = `${uid}-priority-error`
  const categoryErrorId = `${uid}-category-error`
  const suggestedReplyErrorId = `${uid}-suggested-reply-error`

  const dialogRef = useRef<HTMLDialogElement>(null)
  const [values, setValues] = useState<FormState>(INITIAL_STATE)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const triage = useTriageSuggestion()
  const similar = useSimilarTickets({ title: values.title, description: values.description })

  const hasClientErrors = useMemo(
    () => Object.keys(fieldErrors).length > 0,
    [fieldErrors],
  )

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (!dialog.open) {
      dialog.showModal()
    }
    return () => {
      if (dialog.open) {
        dialog.close()
      }
    }
  }, [])

  function handleClose() {
    const dialog = dialogRef.current
    if (dialog?.open) {
      dialog.close()
    }
    onClose()
  }

  function setField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setValues((prev) => ({ ...prev, [key]: value }))
    setFieldErrors((prev) => {
      const mapped = key === 'suggestedReply' ? 'suggested_reply' : key
      if (!prev[mapped as FieldName]) return prev
      const next = { ...prev }
      delete next[mapped as FieldName]
      return next
    })
    setSubmitError(null)
  }

  function handleBlur() {
    setFieldErrors(validate(values))
  }

  async function handleSuggest() {
    const errors = validate(values)
    setFieldErrors(errors)
    if (errors.title || errors.description) return
    await triage.suggest({ title: values.title.trim(), description: values.description.trim() })
  }

  // Do not auto-overwrite user edits; user applies suggestion explicitly.
  const lastAppliedRef = useRef<string | null>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitError(null)

    const errors = validate(values)
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) {
      return
    }

    const input: TicketCreateInput = {
      title: values.title.trim(),
      description: values.description.trim(),
      priority: values.priority,
      category: values.category,
      suggested_reply: values.suggestedReply.trim() ? values.suggestedReply.trim() : null,
    }
    if (triage.suggestion) {
      input.ai_category = triage.suggestion.category
      input.ai_priority = triage.suggestion.priority
      input.triage_source = triage.suggestion.source
    }

    setSubmitting(true)
    try {
      const created = await createTicket(input)
      setValues(INITIAL_STATE)
      setFieldErrors({})
      triage.clear()
      setSubmitting(false)
      const dialog = dialogRef.current
      if (dialog?.open) {
        dialog.close()
      }
      onCreated(created)
    } catch (error: unknown) {
      if (isApiError(error) && error.status === 422) {
        const mapped: FieldErrors = {}
        const unmatched: string[] = []
        for (const detail of error.validationErrors) {
          const field = serverFieldName(detail.field)
          if (field) {
            if (!mapped[field]) mapped[field] = detail.message
          } else {
            unmatched.push(detail.message)
          }
        }
        setFieldErrors(mapped)
        if (unmatched.length > 0 || Object.keys(mapped).length === 0) {
          const fallback = error.problem.detail || 'Please correct the highlighted fields.'
          setSubmitError([unmatched.join(' '), fallback].filter(Boolean).join(' '))
        }
      } else if (isApiError(error)) {
        setSubmitError(error.problem.detail || error.problem.title || 'The ticket could not be created.')
      } else if (error instanceof Error && error.message.trim() !== '') {
        setSubmitError(error.message)
      } else {
        setSubmitError('The ticket could not be created.')
      }
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="modal"
      aria-labelledby={headingId}
      onCancel={(event) => {
        event.preventDefault()
        handleClose()
      }}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          handleClose()
        }
      }}
    >
      <div className="modal__inner">
        <header className="modal__header">
          <div>
            <h2 id={headingId}>New ticket</h2>
            <p className="modal__subtitle">
              Describe the request. Your account will be recorded as the reporter.
            </p>
          </div>
          <button
            type="button"
            className="modal__close"
            onClick={handleClose}
            aria-label="Close new ticket dialog"
          >
            <span aria-hidden="true">x</span>
          </button>
        </header>

        <form id={formId} className="create-ticket__form" onSubmit={handleSubmit} noValidate>
          <div className="modal__body">
            <div className="create-ticket__fields">
              {submitError && <ErrorBanner title="Could not create ticket" message={submitError} />}

              <div className="field">
                <label htmlFor={titleId}>Title</label>
                <input
                  id={titleId}
                  type="text"
                  value={values.title}
                  onChange={(event) => setField('title', event.target.value)}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(fieldErrors.title)}
                  aria-describedby={fieldErrors.title ? titleErrorId : undefined}
                  disabled={submitting}
                  maxLength={120}
                />
                {fieldErrors.title && (
                  <p id={titleErrorId} className="field__error" role="alert">
                    {fieldErrors.title}
                  </p>
                )}
              </div>

              <div className="field">
                <label htmlFor={descriptionId}>Description</label>
                <textarea
                  id={descriptionId}
                  value={values.description}
                  onChange={(event) => setField('description', event.target.value)}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(fieldErrors.description)}
                  aria-describedby={fieldErrors.description ? descriptionErrorId : descriptionHintId}
                  disabled={submitting}
                  rows={5}
                  maxLength={2000}
                />
                {fieldErrors.description ? (
                  <p id={descriptionErrorId} className="field__error" role="alert">
                    {fieldErrors.description}
                  </p>
                ) : (
                  <p id={descriptionHintId} className="field__hint">
                    {values.description.trim().length}/2000 characters
                  </p>
                )}
              </div>

              <TriageSuggestionPanel
                suggestion={triage.suggestion}
                loading={triage.loading}
                error={triage.error}
                onSuggest={() => { void handleSuggest() }}
                onApply={() => {
                  if (!triage.suggestion) return
                  setValues((prev) => ({
                    ...prev,
                    category: triage.suggestion?.category ?? prev.category,
                    priority: triage.suggestion?.priority ?? prev.priority,
                    suggestedReply: triage.suggestion?.suggested_reply ?? prev.suggestedReply,
                  }))
                }}
                onClear={() => { triage.clear(); lastAppliedRef.current = null }}
                disabled={submitting || values.title.trim().length < 3 || values.description.trim().length < 1}
              />

              <SimilarTicketsPanel
                items={similar.items}
                loading={similar.loading}
                error={similar.error}
                hasSearched={similar.hasSearched}
                onRetry={similar.refresh}
                onSelect={(ticketId) => {
                  if (onOpenTicket) {
                    onOpenTicket(ticketId)
                    handleClose()
                  }
                }}
              />

              <div className="field">
                <label htmlFor={categoryId}>Category</label>
                <select
                  id={categoryId}
                  value={values.category}
                  onChange={(event) => setField('category', event.target.value as TicketCategory)}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(fieldErrors.category)}
                  aria-describedby={fieldErrors.category ? categoryErrorId : undefined}
                  disabled={submitting}
                >
                  {CATEGORY_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                {fieldErrors.category && (
                  <p id={categoryErrorId} className="field__error" role="alert">
                    {fieldErrors.category}
                  </p>
                )}
              </div>

              <div className="field">
                <label htmlFor={priorityId}>Priority</label>
                <select
                  id={priorityId}
                  value={values.priority}
                  onChange={(event) => setField('priority', event.target.value as TicketPriority)}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(fieldErrors.priority)}
                  aria-describedby={fieldErrors.priority ? priorityErrorId : undefined}
                  disabled={submitting}
                >
                  {PRIORITY_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                {fieldErrors.priority && (
                  <p id={priorityErrorId} className="field__error" role="alert">
                    {fieldErrors.priority}
                  </p>
                )}
              </div>

              <div className="field">
                <label htmlFor={suggestedReplyId}>Suggested reply (optional)</label>
                <textarea
                  id={suggestedReplyId}
                  value={values.suggestedReply}
                  onChange={(event) => setField('suggestedReply', event.target.value)}
                  onBlur={handleBlur}
                  aria-invalid={Boolean(fieldErrors.suggested_reply)}
                  aria-describedby={fieldErrors.suggested_reply ? suggestedReplyErrorId : undefined}
                  disabled={submitting}
                  rows={4}
                  maxLength={2000}
                />
                {fieldErrors.suggested_reply && (
                  <p id={suggestedReplyErrorId} className="field__error" role="alert">
                    {fieldErrors.suggested_reply}
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="create-ticket__actions">
            {hasClientErrors && (
              <span className="create-ticket__hint" aria-live="polite">
                Fix the highlighted fields before submitting.
              </span>
            )}
            <button type="button" className="button button--secondary" onClick={handleClose} disabled={submitting}>
              Cancel
            </button>
            <button type="submit" form={formId} className="button button--primary" disabled={submitting}>
              {submitting ? 'Creating.' : 'Create ticket'}
            </button>
          </div>
        </form>
      </div>
    </dialog>
  )
}
