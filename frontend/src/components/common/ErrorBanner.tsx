import './common.css'

export interface ErrorBannerProps {
  message: string
  title?: string
  onRetry?: () => void
  retryLabel?: string
}

export function ErrorBanner({
  message,
  title = 'Something went wrong',
  onRetry,
  retryLabel = 'Retry',
}: ErrorBannerProps) {
  return (
    <div className="error-banner" role="alert" aria-live="polite">
      <div className="error-banner__content">
        <p className="error-banner__title">{title}</p>
        <p className="error-banner__message">{message}</p>
      </div>
      {onRetry && (
        <button
          type="button"
          className="error-banner__retry"
          onClick={onRetry}
        >
          {retryLabel}
        </button>
      )}
    </div>
  )
}
