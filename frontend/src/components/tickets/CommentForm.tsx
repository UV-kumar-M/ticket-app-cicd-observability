import { useId, useState } from 'react'
import type { FormEvent } from 'react'
import { isApiError } from '../../api/client'
import { createComment } from '../../api/ticketsApi'
import type { CommentCreateInput, User } from '../../types/api'
import { ErrorBanner } from '../common/ErrorBanner'

export interface CommentFormProps {
  ticketId: number
  users: User[]
  onCreated: () => void
}

interface FormState {
  authorId: string
  body: string
}

type FieldErrors = Partial<Record<'author_id' | 'body', string>>

const INITIAL_STATE: FormState = { authorId: '', body: '' }

function validate(values: FormState): FieldErrors {
  const errors: FieldErrors = {}

  if (!values.authorId) {
    errors.author_id = 'Author is required.'
  } else if (Number.isNaN(Number(values.authorId))) {
    errors.author_id = 'Author is invalid.'
  }

  const body = values.body.trim()
  if (body.length < 1) {
    errors.body = 'Comment is required.'
  } else if (body.length > 1000) {
    errors.body = 'Comment must be 1000 characters or fewer.'
  }

  return errors
}

export function CommentForm({ ticketId, users, onCreated }: CommentFormProps) {
  const uid = useId()
  const authorId = `${uid}-author`
  const bodyId = `${uid}-body`
  const authorErrorId = `${uid}-author-error`
  const bodyErrorId = `${uid}-body-error`

  const [values, setValues] = useState<FormState>(INITIAL_STATE)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  function setField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setValues((current) => ({ ...current, [key]: value }))
    const errorKey: keyof FieldErrors =
      key === 'authorId' ? 'author_id' : 'body'
    setFieldErrors((current) => {
      if (!current[errorKey]) {
        return current
      }
      const next = { ...current }
      delete next[errorKey]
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

    const input: CommentCreateInput = {
      author_id: Number(values.authorId),
      body: values.body.trim(),
    }

    setSubmitting(true)
    try {
      await createComment(ticketId, input)
      setValues((current) => ({ ...current, body: '' }))
      setFieldErrors({})
      onCreated()
    } catch (error: unknown) {
      if (isApiError(error) && error.status === 422) {
        const mapped: FieldErrors = {}
        for (const detail of error.validationErrors) {
          if (detail.field.endsWith('author_id')) {
            mapped.author_id = detail.message
          } else if (detail.field.endsWith('body')) {
            mapped.body = detail.message
          }
        }
        setFieldErrors((current) => ({ ...current, ...mapped }))
        if (Object.keys(mapped).length === 0) {
          setSubmitError(error.problem.detail || 'The comment was rejected.')
        }
      } else if (isApiError(error)) {
        setSubmitError(
          error.problem.detail ||
            error.problem.title ||
            'The comment could not be added.',
        )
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
          <label htmlFor={authorId}>Author</label>
          <select
            id={authorId}
            value={values.authorId}
            onChange={(event) => setField('authorId', event.target.value)}
            onBlur={handleBlur}
            aria-invalid={Boolean(fieldErrors.author_id)}
            aria-describedby={
              fieldErrors.author_id ? authorErrorId : undefined
            }
            disabled={submitting}
          >
            <option value="">Select an author</option>
            {users.map((user) => (
              <option key={user.id} value={String(user.id)}>
                {user.name} ({user.email})
              </option>
            ))}
          </select>
          {fieldErrors.author_id && (
            <p id={authorErrorId} className="field__error" role="alert">
              {fieldErrors.author_id}
            </p>
          )}
        </div>

        <div className="field">
          <label htmlFor={bodyId}>Comment</label>
          <textarea
            id={bodyId}
            value={values.body}
            onChange={(event) => setField('body', event.target.value)}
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
              : 'Comments appear in chronological order.'}
          </span>
        </div>
      </form>
    </section>
  )
}
