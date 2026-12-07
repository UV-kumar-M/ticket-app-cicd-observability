import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createTicket } from '../../api/ticketsApi'
import { isApiError } from '../../api/client'
import type { Ticket, TicketCreateInput, TicketPriority, User } from '../../types/api'
import { ErrorBanner } from '../common/ErrorBanner'
import { LoadingState } from '../common/LoadingState'

const PRIORITY_OPTIONS: ReadonlyArray<{ value: TicketPriority; label: string }> = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'critical', label: 'Critical' },
]

const FIELD_NAMES = ['title', 'description', 'priority', 'reporter_id'] as const

type FieldName = (typeof FIELD_NAMES)[number]
type FieldErrors = Partial<Record<FieldName, string>>

export interface CreateTicketFormProps {
  users: User[]
  usersLoading: boolean
  usersError: string | null
  onRefreshUsers: () => void
  onClose: () => void
  onCreated: (ticket: Ticket) => void
}

interface FormState {
  title: string
  description: string
  priority: TicketPriority
  reporterId: string
}

const INITIAL_STATE: FormState = {
  title: '',
  description: '',
  priority: 'medium',
  reporterId: '',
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

  if (!values.reporterId) {
    errors.reporter_id = 'Reporter is required.'
  } else if (Number.isNaN(Number(values.reporterId))) {
    errors.reporter_id = 'Reporter is invalid.'
  }

  return errors
}

function serverFieldName(field: string): FieldName | null {
  const last = field.split('.').pop() ?? ''
  return (FIELD_NAMES as readonly string[]).includes(last)
    ? (last as FieldName)
    : null
}

/**
 * Accessible modal dialog wrapping the create-ticket form. The component is
 * mounted only while open, so each visit starts with clean state. Native
 * `<dialog>` provides focus trapping and Escape handling.
 */
export function CreateTicketForm({
  users,
  usersLoading,
  usersError,
  onRefreshUsers,
  onClose,
  onCreated,
}: CreateTicketFormProps) {
  const uid = useId()
  const formId = `${uid}-form`
  const headingId = `${uid}-heading`
  const descriptionHintId = `${uid}-description-hint`
  const titleId = `${uid}-title`
  const descriptionId = `${uid}-description`
  const priorityId = `${uid}-priority`
  const reporterIdId = `${uid}-reporter`
  const titleErrorId = `${uid}-title-error`
  const descriptionErrorId = `${uid}-description-error`
  const priorityErrorId = `${uid}-priority-error`
  const reporterErrorId = `${uid}-reporter-error`

  const dialogRef = useRef<HTMLDialogElement>(null)
  const [values, setValues] = useState<FormState>(INITIAL_STATE)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const hasClientErrors = useMemo(
    () => Object.keys(fieldErrors).length > 0,
    [fieldErrors],
  )

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) {
      return
    }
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
    const mapKey: FieldName = key === 'reporterId' ? 'reporter_id' : key
    setFieldErrors((prev) => {
      if (!prev[mapKey]) {
        return prev
      }
      const next = { ...prev }
      delete next[mapKey]
      return next
    })
    setSubmitError(null)
  }

  function handleBlur() {
    setFieldErrors(validate(values))
  }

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
      reporter_id: Number(values.reporterId),
    }

    setSubmitting(true)
    try {
      const created = await createTicket(input)
      setValues(INITIAL_STATE)
      setFieldErrors({})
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
            if (!mapped[field]) {
              mapped[field] = detail.message
            }
          } else {
            unmatched.push(detail.message)
          }
        }
        setFieldErrors(mapped)
        if (unmatched.length > 0 || Object.keys(mapped).length === 0) {
          const fallback =
            error.problem.detail || 'Please correct the highlighted fields.'
          setSubmitError(
            [unmatched.join(' '), fallback].filter(Boolean).join(' '),
          )
        }
      } else if (isApiError(error)) {
        setSubmitError(
          error.problem.detail ||
            error.problem.title ||
            'The ticket could not be created.',
        )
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
              Describe the request and choose who reported it.
            </p>
          </div>
          <button
            type="button"
            className="modal__close"
            onClick={handleClose}
            aria-label="Close new ticket dialog"
          >
            <span aria-hidden="true">×</span>
          </button>
        </header>

        {usersLoading && (
          <div className="modal__body">
            <LoadingState message="Loading users…" />
          </div>
        )}

        {!usersLoading && usersError && (
          <div className="modal__body">
            <ErrorBanner
              title="Could not load users"
              message={usersError}
              onRetry={onRefreshUsers}
              retryLabel="Retry users"
            />
          </div>
        )}

        {!usersLoading && !usersError && (
          <form
            id={formId}
            className="create-ticket__form"
            onSubmit={handleSubmit}
            noValidate
          >
            <div className="modal__body">
              <div className="create-ticket__fields">
                {submitError && (
                  <ErrorBanner
                    title="Could not create ticket"
                    message={submitError}
                  />
                )}

                <div className="field">
                  <label htmlFor={titleId}>Title</label>
                  <input
                    id={titleId}
                    type="text"
                    value={values.title}
                    onChange={(event) => setField('title', event.target.value)}
                    onBlur={handleBlur}
                    aria-invalid={Boolean(fieldErrors.title)}
                    aria-describedby={
                      fieldErrors.title ? titleErrorId : undefined
                    }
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
                    onChange={(event) =>
                      setField('description', event.target.value)
                    }
                    onBlur={handleBlur}
                    aria-invalid={Boolean(fieldErrors.description)}
                    aria-describedby={
                      fieldErrors.description
                        ? descriptionErrorId
                        : descriptionHintId
                    }
                    disabled={submitting}
                    rows={5}
                    maxLength={2000}
                  />
                  {fieldErrors.description ? (
                    <p
                      id={descriptionErrorId}
                      className="field__error"
                      role="alert"
                    >
                      {fieldErrors.description}
                    </p>
                  ) : (
                    <p id={descriptionHintId} className="field__hint">
                      {values.description.trim().length}/2000 characters
                    </p>
                  )}
                </div>

                <div className="create-ticket__row">
                  <div className="field">
                    <label htmlFor={priorityId}>Priority</label>
                    <select
                      id={priorityId}
                      value={values.priority}
                      onChange={(event) =>
                        setField(
                          'priority',
                          event.target.value as TicketPriority,
                        )
                      }
                      onBlur={handleBlur}
                      aria-invalid={Boolean(fieldErrors.priority)}
                      aria-describedby={
                        fieldErrors.priority ? priorityErrorId : undefined
                      }
                      disabled={submitting}
                    >
                      {PRIORITY_OPTIONS.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                    {fieldErrors.priority && (
                      <p
                        id={priorityErrorId}
                        className="field__error"
                        role="alert"
                      >
                        {fieldErrors.priority}
                      </p>
                    )}
                  </div>

                  <div className="field">
                    <label htmlFor={reporterIdId}>Reporter</label>
                    <select
                      id={reporterIdId}
                      value={values.reporterId}
                      onChange={(event) =>
                        setField('reporterId', event.target.value)
                      }
                      onBlur={handleBlur}
                      aria-invalid={Boolean(fieldErrors.reporter_id)}
                      aria-describedby={
                        fieldErrors.reporter_id ? reporterErrorId : undefined
                      }
                      disabled={submitting}
                    >
                      <option value="">Select a reporter</option>
                      {users.map((user) => (
                        <option key={user.id} value={String(user.id)}>
                          {user.name} ({user.email})
                        </option>
                      ))}
                    </select>
                    {fieldErrors.reporter_id && (
                      <p
                        id={reporterErrorId}
                        className="field__error"
                        role="alert"
                      >
                        {fieldErrors.reporter_id}
                      </p>
                    )}
                  </div>
                </div>
              </div>
            </div>

            <div className="create-ticket__actions">
              {hasClientErrors && (
                <span className="create-ticket__hint" aria-live="polite">
                  Fix the highlighted fields before submitting.
                </span>
              )}
              <button
                type="button"
                className="button button--secondary"
                onClick={handleClose}
                disabled={submitting}
              >
                Cancel
              </button>
              <button
                type="submit"
                form={formId}
                className="button button--primary"
                disabled={submitting}
              >
                {submitting ? 'Creating…' : 'Create ticket'}
              </button>
            </div>
          </form>
        )}

        {(usersLoading || usersError) && (
          <div className="create-ticket__actions">
            <button
              type="button"
              className="button button--secondary"
              onClick={handleClose}
            >
              Cancel
            </button>
          </div>
        )}
      </div>
    </dialog>
  )
}
