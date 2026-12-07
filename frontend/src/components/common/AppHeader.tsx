export interface AppHeaderProps {
  countText: string
  onNewTicket: () => void
}

/** Sticky product header with the live ticket count and primary action. */
export function AppHeader({ countText, onNewTicket }: AppHeaderProps) {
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
        <button
          type="button"
          className="button button--primary"
          onClick={onNewTicket}
        >
          <span aria-hidden="true">+</span> New Ticket
        </button>
      </div>
    </header>
  )
}
