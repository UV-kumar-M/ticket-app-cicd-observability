export interface AppHeaderProps {
  countText: string
  userLabel?: string | null
  onNewTicket: () => void
  onOpenAssistant?: () => void
  onLogout?: () => void
}

/** Sticky product header with the live ticket count and primary action. */
export function AppHeader({ countText, userLabel, onNewTicket, onOpenAssistant, onLogout }: AppHeaderProps) {
  return (
    <header className="app-header">
      <div className="app-header__inner">
        <div className="app-header__brand">
          <span className="app-header__mark" aria-hidden="true">
            SD
          </span>
          <div>
            <h1 className="app-header__title">Support Desk</h1>
            <p className="app-header__count" aria-live="polite">
              {countText}
            </p>
          </div>
        </div>
        <div className="app-header__actions">
          {userLabel && <p className="app-header__user">{userLabel}</p>}
          {onOpenAssistant && (
            <button type="button" className="button button--secondary" onClick={onOpenAssistant}>
              Support assistant
            </button>
          )}
          <button
            type="button"
            className="button button--primary"
            onClick={onNewTicket}
          >
            <span aria-hidden="true">+</span> New Ticket
          </button>
          {onLogout && (
            <button type="button" className="button button--secondary" onClick={onLogout}>
              Sign out
            </button>
          )}
        </div>
      </div>
    </header>
  )
}
