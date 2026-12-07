import { useId } from 'react'
import type { Comment } from '../../types/api'

const DATE_TIME_FORMATTER = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
})

function formatDateTime(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : DATE_TIME_FORMATTER.format(date)
}

export interface CommentListProps {
  comments: Comment[]
  authorNames: ReadonlyMap<number, string>
}

export function CommentList({ comments, authorNames }: CommentListProps) {
  const uid = useId()
  const headingId = `${uid}-comments-heading`
  const countText =
    comments.length === 1 ? '1 comment' : `${comments.length} comments`

  return (
    <section className="comment-list" aria-labelledby={headingId}>
      <div className="comment-list__header">
        <h3 id={headingId}>Comments</h3>
        <p className="comment-list__count" aria-live="polite">
          {countText}
        </p>
      </div>

      {comments.length === 0 ? (
        <p className="comment-list__empty">
          No comments have been added to this ticket yet.
        </p>
      ) : (
        <ol className="comment-list__items">
          {comments.map((comment) => (
            <li key={comment.id} className="comment">
              <div className="comment__meta">
                <span className="comment__author">
                  {authorNames.get(comment.author_id) ??
                    `User #${comment.author_id}`}
                </span>
                <time dateTime={comment.created_at}>
                  {formatDateTime(comment.created_at)}
                </time>
              </div>
              <p className="comment__body">{comment.body}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
