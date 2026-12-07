/**
 * Types mirroring the Day 10 `ticket-api-persistence` schemas.
 * JSON timestamps are ISO-8601 strings with an explicit UTC offset.
 */

export type UserRole = 'requester' | 'agent'

export type TicketStatus = 'open' | 'in_progress' | 'resolved' | 'closed'

export type TicketPriority = 'low' | 'medium' | 'high' | 'critical'

/** A user returned by `GET /users`. */
export interface User {
  id: number
  name: string
  email: string
  role: UserRole
  created_at: string
}

/** A ticket returned by `GET /tickets` and the write endpoints. */
export interface Ticket {
  id: number
  title: string
  description: string
  status: TicketStatus
  priority: TicketPriority
  reporter_id: number
  created_at: string
  updated_at: string
}

/** A comment returned by the comment endpoints. */
export interface Comment {
  id: number
  ticket_id: number
  author_id: number
  body: string
  created_at: string
}

/** A ticket plus its reporter and comments (`GET /tickets/{id}`). */
export interface TicketDetail extends Ticket {
  reporter: User
  comments: Comment[]
}

/** The pagination envelope used by every list endpoint. */
export interface PaginatedResponse<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export type TicketListResponse = PaginatedResponse<Ticket>
export type UserListResponse = PaginatedResponse<User>
export type CommentListResponse = PaginatedResponse<Comment>

/** Request body for `POST /tickets`. */
export interface TicketCreateInput {
  title: string
  description: string
  priority?: TicketPriority
  status?: TicketStatus
  reporter_id: number
}

/** Request body for `PATCH /tickets/{id}` (only supplied fields change). */
export interface TicketUpdateInput {
  title?: string
  description?: string
  status?: TicketStatus
  priority?: TicketPriority
}

/** Request body for `POST /tickets/{id}/comments`. */
export interface CommentCreateInput {
  author_id: number
  body: string
}

/** Query parameters accepted by `GET /tickets`. */
export interface TicketFilters {
  status?: TicketStatus
  priority?: TicketPriority
  limit?: number
  offset?: number
}

/** Query parameters shared by paginated list endpoints. */
export interface PaginationParams {
  limit?: number
  offset?: number
}

/** One field-level failure from a `422 Validation Error` response. */
export interface ValidationErrorDetail {
  field: string
  message: string
  type: string
}

/** RFC 9457 Problem Details body returned on every error response. */
export interface ProblemDetails {
  type: string
  title: string
  status: number
  detail: string
  instance: string
}

/** `422` Problem Details extended with field-level validation errors. */
export interface ValidationProblemDetails extends ProblemDetails {
  errors: ValidationErrorDetail[]
}
