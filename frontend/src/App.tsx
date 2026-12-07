import { LoginForm } from './components/auth/LoginForm'
import { LoadingState } from './components/common/LoadingState'
import { TicketWorkspace } from './components/tickets/TicketWorkspace'
import { useAuth } from './hooks/useAuth'
import './App.css'

function App() {
  const auth = useAuth()

  if (auth.loading && !auth.user) {
    return (
      <div className="app app--loading">
        <main className="login-page">
          <LoadingState message="Checking your session…" />
        </main>
      </div>
    )
  }

  if (!auth.user) {
    return (
      <div className="app app--auth">
        <LoginForm
          loading={auth.loading}
          error={auth.error}
          onSubmit={auth.login}
          onDismissError={auth.clearError}
        />
      </div>
    )
  }

  return (
    <div className="app">
      <TicketWorkspace key={auth.user.id} user={auth.user} onLogout={() => auth.logout()} />
    </div>
  )
}

export default App
