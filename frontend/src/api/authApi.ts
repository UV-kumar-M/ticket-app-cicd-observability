/** Typed operations for authentication endpoints. */
import type { TokenResponse, User } from '../types/api'
import { apiRequest } from './client'

/** `POST /auth/token` (OAuth2PasswordRequestForm, x-www-form-urlencoded). */
export function login(
  email: string,
  password: string,
  signal?: AbortSignal,
): Promise<TokenResponse> {
  const body = new URLSearchParams()
  body.set('username', email)
  body.set('password', password)
  return apiRequest<TokenResponse>('/auth/token', {
    method: 'POST',
    body,
    signal,
  })
}

/** `GET /auth/me` for the currently authenticated user. */
export function getCurrentUser(signal?: AbortSignal): Promise<User> {
  return apiRequest<User>('/auth/me', { signal })
}
