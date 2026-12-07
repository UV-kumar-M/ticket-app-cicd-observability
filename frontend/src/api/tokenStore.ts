const TOKEN_KEY = 'support-desk.access-token'

let memoryToken: string | null = null

function canUseStorage(): boolean {
  return typeof window !== 'undefined' && typeof window.localStorage !== 'undefined'
}

export function getStoredToken(): string | null {
  if (memoryToken) {
    return memoryToken
  }
  if (!canUseStorage()) {
    return null
  }
  try {
    const token = window.localStorage.getItem(TOKEN_KEY)
    memoryToken = token && token.trim() !== '' ? token : null
    return memoryToken
  } catch {
    return memoryToken
  }
}

export function setStoredToken(token: string): void {
  memoryToken = token
  if (!canUseStorage()) {
    return
  }
  try {
    window.localStorage.setItem(TOKEN_KEY, token)
  } catch {
    // Keep the in-memory token when storage is unavailable.
  }
}

export function clearStoredToken(): void {
  memoryToken = null
  if (!canUseStorage()) {
    return
  }
  try {
    window.localStorage.removeItem(TOKEN_KEY)
  } catch {
    // Keep memory cleared even when storage is unavailable.
  }
}
