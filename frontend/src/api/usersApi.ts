/** Typed operations for the `/users` endpoint. */
import type { PaginationParams, UserListResponse } from '../types/api'
import { apiRequest, buildQueryString } from './client'

/**
 * `GET /users`
 *
 * Callers that need every user for a select control should pass
 * `{ limit: 100, offset: 0 }` (the backend maximum page size).
 */
export function listUsers(
  params: PaginationParams = {},
  signal?: AbortSignal,
): Promise<UserListResponse> {
  const query = buildQueryString({
    limit: params.limit,
    offset: params.offset,
  })
  return apiRequest<UserListResponse>(`/users${query}`, { signal })
}
