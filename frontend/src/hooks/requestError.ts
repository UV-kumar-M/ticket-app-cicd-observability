/** Shared conversion of a rejected request into user-facing message text. */
import { isApiError } from '../api/client'

export function requestErrorMessage(error: unknown, fallback: string): string {
  if (isApiError(error)) {
    return error.problem.detail || error.problem.title || fallback
  }

  if (error instanceof Error && error.message.trim() !== '') {
    return error.message
  }

  return fallback
}
