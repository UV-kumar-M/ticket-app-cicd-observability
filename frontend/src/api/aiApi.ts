/** Typed operations for AI endpoints. */
import type { ChatRequest, TriageRequest, TriageSuggestion } from '../types/api'
import { apiRequest, apiStream } from './client'

export function requestTriage(
  input: TriageRequest,
  signal?: AbortSignal,
): Promise<TriageSuggestion> {
  return apiRequest<TriageSuggestion>('/ai/triage', {
    method: 'POST',
    body: input,
    signal,
  })
}

/**
 * Open a streaming chat response. The caller reads `response.body` so each
 * decoded chunk can be appended to state as soon as it arrives.
 */
export function requestChatStream(
  input: ChatRequest,
  signal?: AbortSignal,
): Promise<Response> {
  return apiStream('/ai/chat', {
    method: 'POST',
    body: input,
    signal,
  })
}
