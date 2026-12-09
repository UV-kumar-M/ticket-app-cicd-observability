/**
 * Types mirroring the ticket-api backend schemas.
 * JSON timestamps are ISO-8601 strings with an explicit UTC offset.
 */

export type UserRole = 'employee' | 'agent'

export type TicketStatus = 'open' | 'in_progress' | 'resolved' | 'closed'

export type TicketPriority = 'low' | 'medium' | 'high' | 'critical'

export type TicketCategory = 'general' | 'it' | 'access' | 'billing' | 'hr' | 'facilities'

export type TriageCategory = Exclude<TicketCategory, 'general'>

export type TriageSource = 'ai' | 'manual triage'

export type SlaState = 'overdue' | 'due_soon' | 'on_track'

/** A user returned by `/users` and `/auth/me`. */
export interface User {
  id: number
  name: string
  email: string
  role: UserRole
  created_at: string
}

/** OAuth2 bearer token response. */
export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
}

/** Login credentials submitted to the auth form. */
export interface LoginCredentials {
  email: string
  password: string
}

/** A ticket returned by `/tickets` and the write endpoints. */
export interface Ticket {
  id: number
  title: string
  description: string
  status: TicketStatus
  priority: TicketPriority
  category: TicketCategory
  suggested_reply: string | null
  reporter_id: number
  created_at: string
  updated_at: string
  sla_due_at: string
  is_overdue: boolean
  sla_state: SlaState
}

/** Role-scoped SLA summary counts. */
export interface SlaSummary {
  total: number
  overdue: number
  due_soon: number
  on_track: number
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
  category?: TicketCategory
  suggested_reply?: string | null
  ai_category?: TicketCategory | null
  ai_priority?: TicketPriority | null
  triage_source?: TriageSource | null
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

/** Request body for `POST /ai/triage`. */
export interface TriageRequest {
  title: string
  description: string
}

/** Response from `POST /ai/triage`. */
export interface TriageSuggestion {
  category: TicketCategory
  priority: TicketPriority
  suggested_reply: string
  source: TriageSource
}

/** Chat message sent to /ai/chat. */
export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

/** Request body for `POST /ai/chat`. */
export interface ChatRequest {
  messages: ChatMessage[]
}

/** Request body for `POST /kb/similar`. */
export interface SimilarTicketsRequest {
  query: string
  exclude_ticket_id?: number | null
}

/** One similar-ticket match. */
export interface SimilarTicketMatch {
  ticket_id: number
  title: string
  category: TicketCategory
  status: Extract<TicketStatus, 'resolved' | 'closed'>
  resolution_snippet: string
  similarity: number
  navigable: boolean
}

/** Response from `POST /kb/similar`. */
export interface SimilarTicketsResponse {
  items: SimilarTicketMatch[]
}

/** Response from `POST /kb/reindex`. */
export interface KbReindexResponse {
  indexed: number
  skipped: number
  removed: number
  total: number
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
