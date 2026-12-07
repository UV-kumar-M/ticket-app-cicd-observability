import { useId, useState } from 'react'
import type { FormEvent } from 'react'
import { isApiError } from '../../api/client'
import { createComment } from '../../api/ticketsApi'
import type { CommentCreateInput } from '../../types/api'
import { ErrorBanner } from '../common/ErrorBanner'

export interface CommentFormProps {
  ticketId: number
  onCreated: () => void
}

interface FormState {
  body: string
}

type FieldErrors = Partial<Record<'body', string>>

const INITIAL_STATE: FormState = { body: '' }

function validate(values: FormState): FieldErrors {
  const errors: FieldErrors = {}
  const body = values.body.trim()
  if (body.length < 1) {
    errors.body = 'Comment is required.'
  } else if (body.length > 1000) {
    errors.body = 'Comment must be 1000 characters or fewer.'
  }
  return errors
}

export function CommentForm({ ticketId, onCreated }: CommentFormProps) {
  const uid = useId()
  const bodyId = `${uid}-body`
  const bodyErrorId = `${uid}-body-error`

  const [values, setValues] = useState<FormState>(INITIAL_STATE)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  function setBody(value: string) {
    setValues({ body: value })
    setFieldErrors((current) => {
      if (!current.body) return current
      const next = { ...current }
      delete next.body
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

    const input: CommentCreateInput = { body: values.body.trim() }
    setSubmitting(true)
    try {
      await createComment(ticketId, input)
      setValues(INITIAL_STATE)
      setFieldErrors({})
      onCreated()
    } catch (error: unknown) {
      if (isApiError(error) && error.status === 422) {
        const mapped: FieldErrors = {}
        for (const detail of error.validationErrors) {
          if (detail.field.endsWith('body')) {
            mapped.body = detail.message
          }
        }
        setFieldErrors((current) => ({ ...current, ...mapped }))
        if (Object.keys(mapped).length === 0) {
          setSubmitError(error.problem.detail || 'The comment was rejected.')
        }
      } else if (isApiError(error)) {
        setSubmitError(error.problem.detail || error.problem.title || 'The comment could not be added.')
      } else if (error instanceof Error && error.message.trim() !== '') {
        setSubmitError(error.message)
      } else {
        setSubmitError('The comment could not be added.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="comment-form" aria-labelledby={`${uid}-heading`}>
      <h3 id={`${uid}-heading`}>Add a comment</h3>

      {submitError && (
        <ErrorBanner title="Could not add comment" message={submitError} />
      )}

      <form className="comment-form__form" onSubmit={handleSubmit} noValidate>
        <div className="field">
          <label htmlFor={bodyId}>Comment</label>
          <textarea
            id={bodyId}
            value={values.body}
            onChange={(event) => setBody(event.target.value)}
            onBlur={handleBlur}
            aria-invalid={Boolean(fieldErrors.body)}
            aria-describedby={fieldErrors.body ? bodyErrorId : undefined}
            disabled={submitting}
            rows={4}
            maxLength={1000}
          />
          {fieldErrors.body && (
            <p id={bodyErrorId} className="field__error" role="alert">
              {fieldErrors.body}
            </p>
          )}
        </div>

        <div className="comment-form__actions">
          <button
            type="submit"
            className="button button--primary"
            disabled={submitting}
          >
            {submitting ? 'Adding…' : 'Add comment'}
          </button>
          <span className="comment-form__hint" role="status" aria-live="polite">
            {submitting
              ? 'Adding your comment…'
              : 'Your account is used as the comment author.'}
          </span>
        </div>
      </form>
    </section>
  )
}
