/** Typed operations for the `/tickets` and nested `/comments` endpoints. */
import type {
  Comment,
  CommentCreateInput,
  CommentListResponse,
  PaginationParams,
  SlaSummary,
  Ticket,
  TicketCreateInput,
  TicketDetail,
  TicketFilters,
  TicketListResponse,
  TicketUpdateInput,
} from '../types/api'
import { apiRequest, buildQueryString } from './client'

function ticketPath(ticketId: number): string {
  return `/tickets/${encodeURIComponent(String(ticketId))}`
}

/** `GET /tickets` with optional status/priority filters and pagination. */
export function listTickets(
  params: TicketFilters = {},
  signal?: AbortSignal,
): Promise<TicketListResponse> {
  const query = buildQueryString({
    status: params.status,
    priority: params.priority,
    limit: params.limit,
    offset: params.offset,
  })
  return apiRequest<TicketListResponse>(`/tickets${query}`, { signal })
}

/** `GET /tickets/{id}` including the reporter and ordered comments. */
export function getTicket(
  ticketId: number,
  signal?: AbortSignal,
): Promise<TicketDetail> {
  return apiRequest<TicketDetail>(ticketPath(ticketId), { signal })
}

/** `POST /tickets` */
export function createTicket(
  input: TicketCreateInput,
  signal?: AbortSignal,
): Promise<Ticket> {
  return apiRequest<Ticket>('/tickets', {
    method: 'POST',
    body: input,
    signal,
  })
}

/** `PATCH /tickets/{id}` */
export function updateTicket(
  ticketId: number,
  input: TicketUpdateInput,
  signal?: AbortSignal,
): Promise<Ticket> {
  return apiRequest<Ticket>(ticketPath(ticketId), {
    method: 'PATCH',
    body: input,
    signal,
  })
}

/** `DELETE /tickets/{id}` (`204 No Content`). */
export function deleteTicket(
  ticketId: number,
  signal?: AbortSignal,
): Promise<void> {
  return apiRequest<void>(ticketPath(ticketId), {
    method: 'DELETE',
    signal,
  })
}

/** `GET /tickets/{id}/comments` ordered by `created_at` ascending. */
export function listComments(
  ticketId: number,
  params: PaginationParams = {},
  signal?: AbortSignal,
): Promise<CommentListResponse> {
  const query = buildQueryString({
    limit: params.limit,
    offset: params.offset,
  })
  return apiRequest<CommentListResponse>(
    `${ticketPath(ticketId)}/comments${query}`,
    { signal },
  )
}

/** `POST /tickets/{id}/comments` */
export function createComment(
  ticketId: number,
  input: CommentCreateInput,
  signal?: AbortSignal,
): Promise<Comment> {
  return apiRequest<Comment>(`${ticketPath(ticketId)}/comments`, {
    method: 'POST',
    body: input,
    signal,
  })
}

/** `GET /tickets/sla-summary` for the current user's role scope. */
export function getSlaSummary(signal?: AbortSignal): Promise<SlaSummary> {
  return apiRequest<SlaSummary>('/tickets/sla-summary', { signal })
}
