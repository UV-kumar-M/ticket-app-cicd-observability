/** Typed operations for knowledge-base endpoints. */
import type {
  KbReindexResponse,
  SimilarTicketsRequest,
  SimilarTicketsResponse,
} from '../types/api'
import { apiRequest } from './client'

export function findSimilarTickets(
  input: SimilarTicketsRequest,
  signal?: AbortSignal,
): Promise<SimilarTicketsResponse> {
  return apiRequest<SimilarTicketsResponse>('/kb/similar', {
    method: 'POST',
    body: input,
    signal,
  })
}

export function reindexKnowledgeBase(signal?: AbortSignal): Promise<KbReindexResponse> {
  return apiRequest<KbReindexResponse>('/kb/reindex', {
    method: 'POST',
    signal,
  })
}
