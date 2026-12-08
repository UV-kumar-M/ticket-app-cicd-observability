/**
 * Typed `fetch` wrapper for the Ticket API.
 *
 * - Resolves paths against `VITE_API_BASE_URL`.
 * - Forwards `AbortSignal`s so callers can cancel in-flight requests.
 * - Parses RFC 9457 `application/problem+json` bodies, including the
 *   field-level `errors` array returned by `422 Validation Error` responses.
 */
import type {
  ProblemDetails,
  ValidationErrorDetail,
} from '../types/api'
import { getStoredToken } from './tokenStore'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')

const NETWORK_PROBLEM_TITLE = 'Network Error'
const NETWORK_PROBLEM_DETAIL =
  'The API could not be reached. Check your connection and try again.'

type QueryValue = string | number | boolean | null | undefined

let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export interface ApiRequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'
  /** Plain object serialized as JSON, or URLSearchParams for form-encoded bodies. */
  body?: unknown
  signal?: AbortSignal
  headers?: Record<string, string>
}

/** Error thrown for non-2xx responses and network failures. */
export class ApiError extends Error {
  /** HTTP status, or `0` when the request never reached the API. */
  readonly status: number
  readonly problem: ProblemDetails
  readonly validationErrors: ValidationErrorDetail[]
  /** First message per field, convenient for form error mapping. */
  readonly fieldErrors: Readonly<Record<string, string>>

  constructor(
    problem: ProblemDetails,
    validationErrors: ValidationErrorDetail[] = [],
  ) {
    super(problem.detail || problem.title)
    this.name = 'ApiError'
    this.status = problem.status
    this.problem = problem
    this.validationErrors = validationErrors
    this.fieldErrors = validationErrors.reduce<Record<string, string>>(
      (fields, error) => {
        if (!(error.field in fields)) {
          fields[error.field] = error.message
        }
        return fields
      },
      {},
    )
  }
}

/** Narrow an unknown caught value to an {@link ApiError}. */
export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError
}

/** Serialize defined query parameters, returning `''` when none remain. */
export function buildQueryString(
  params: Record<string, QueryValue>,
): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') {
      continue
    }
    search.set(key, String(value))
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function readString(
  record: Record<string, unknown> | null,
  key: string,
): string | null {
  const value = record?.[key]
  return typeof value === 'string' && value.trim() !== '' ? value : null
}

function createProblem(
  status: number,
  title: string,
  detail: string,
  instance: string,
): ProblemDetails {
  return { type: 'about:blank', title, status, detail, instance }
}

function parseValidationErrors(value: unknown): ValidationErrorDetail[] {
  if (!Array.isArray(value)) {
    return []
  }

  const errors: ValidationErrorDetail[] = []
  for (const item of value) {
    const record = asRecord(item)
    const message = readString(record, 'message')
    if (!record || !message) {
      continue
    }
    errors.push({
      field: readString(record, 'field') ?? 'body',
      message,
      type: readString(record, 'type') ?? 'value_error',
    })
  }
  return errors
}

function parseProblem(
  payload: unknown,
  status: number,
  instance: string,
  fallbackDetail: string,
): ProblemDetails {
  const record = asRecord(payload)
  const payloadStatus = record?.status

  return {
    type: readString(record, 'type') ?? 'about:blank',
    title: readString(record, 'title') ?? `HTTP ${status}`,
    status:
      typeof payloadStatus === 'number' && Number.isInteger(payloadStatus)
        ? payloadStatus
        : status,
    detail: readString(record, 'detail') ?? fallbackDetail,
    instance: readString(record, 'instance') ?? instance,
  }
}

async function readJsonBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (text.trim() === '') {
    return null
  }
  try {
    return JSON.parse(text) as unknown
  } catch {
    return null
  }
}

function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' &&
    error !== null &&
    'name' in error &&
    (error as { name?: unknown }).name === 'AbortError'
  )
}

function isFormEncodedBody(body: unknown): body is URLSearchParams {
  return typeof URLSearchParams !== 'undefined' && body instanceof URLSearchParams
}

function buildHeaders(
  body: unknown,
  headers: Record<string, string> | undefined,
  accept = 'application/json, application/problem+json',
): { requestHeaders: Record<string, string>; requestBody: BodyInit | undefined } {
  const token = getStoredToken()
  const formEncoded = isFormEncodedBody(body)
  return {
    requestHeaders: {
      Accept: accept,
      ...(body === undefined || formEncoded ? {} : { 'Content-Type': 'application/json' }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    requestBody:
      body === undefined ? undefined : formEncoded ? body : JSON.stringify(body),
  }
}

/**
 * Perform a typed request and return the parsed JSON body.
 * `204 No Content` (and empty bodies) resolve to `undefined`.
 *
 * @throws {ApiError} for non-2xx responses and network failures.
 * @throws {DOMException} with name `AbortError` when the signal is aborted.
 */
export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { method = 'GET', body, signal, headers } = options
  const instance = buildUrl(path)
  const { requestHeaders, requestBody } = buildHeaders(body, headers)

  let response: Response
  try {
    response = await fetch(instance, {
      method,
      signal,
      headers: requestHeaders,
      body: requestBody,
    })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new ApiError(
      createProblem(0, NETWORK_PROBLEM_TITLE, NETWORK_PROBLEM_DETAIL, instance),
    )
  }

  const payload = await readJsonBody(response)

  if (!response.ok) {
    const record = asRecord(payload)
    const problem = parseProblem(
      record,
      response.status,
      instance,
      response.statusText || `Request failed with status ${response.status}.`,
    )
    const validationErrors = parseValidationErrors(record?.errors)
    if (response.status === 401) {
      unauthorizedHandler?.()
    }
    throw new ApiError(problem, validationErrors)
  }

  return (payload ?? undefined) as T
}

/**
 * Perform a request and return the raw Response for streaming reads.
 * Non-2xx responses are parsed as Problem Details and thrown as ApiError.
 */
export async function apiStream(
  path: string,
  options: ApiRequestOptions = {},
): Promise<Response> {
  const { method = 'POST', body, signal, headers } = options
  const instance = buildUrl(path)
  const { requestHeaders, requestBody } = buildHeaders(
    body,
    headers,
    'text/plain, application/problem+json',
  )

  let response: Response
  try {
    response = await fetch(instance, {
      method,
      signal,
      headers: requestHeaders,
      body: requestBody,
    })
  } catch (error) {
    if (isAbortError(error)) {
      throw error
    }
    throw new ApiError(
      createProblem(0, NETWORK_PROBLEM_TITLE, NETWORK_PROBLEM_DETAIL, instance),
    )
  }

  if (!response.ok) {
    const payload = await readJsonBody(response)
    const record = asRecord(payload)
    const problem = parseProblem(
      record,
      response.status,
      instance,
      response.statusText || `Request failed with status ${response.status}.`,
    )
    const validationErrors = parseValidationErrors(record?.errors)
    if (response.status === 401) {
      unauthorizedHandler?.()
    }
    throw new ApiError(problem, validationErrors)
  }

  return response
}
