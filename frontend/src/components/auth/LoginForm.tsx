import { useId, useState } from 'react'
import type { FormEvent } from 'react'
import { ErrorBanner } from '../common/ErrorBanner'

export interface LoginFormProps {
  loading: boolean
  error: string | null
  onSubmit: (email: string, password: string) => Promise<boolean>
  onDismissError: () => void
}

export function LoginForm({ loading, error, onSubmit, onDismissError }: LoginFormProps) {
  const uid = useId()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await onSubmit(email.trim(), password)
  }

  return (
    <main className="login-page">
      <section className="login-card" aria-labelledby={`${uid}-heading`}>
        <p className="login-card__eyebrow">Support Desk</p>
        <h1 id={`${uid}-heading`}>Sign in</h1>
        <p className="login-card__subtitle">Use your seeded employee or agent account to view tickets and SLA status.</p>

        {error && <ErrorBanner title="Sign in problem" message={error} onRetry={onDismissError} retryLabel="Dismiss" />}

        <form className="login-form" onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label htmlFor={`${uid}-email`}>Email</label>
            <input
              id={`${uid}-email`}
              name="email"
              type="email"
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              disabled={loading}
              required
            />
          </div>

          <div className="field">
            <label htmlFor={`${uid}-password`}>Password</label>
            <input
              id={`${uid}-password`}
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              disabled={loading}
              required
            />
          </div>

          <button type="submit" className="button button--primary login-form__submit" disabled={loading}>
            {loading ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </section>
    </main>
  )
}
