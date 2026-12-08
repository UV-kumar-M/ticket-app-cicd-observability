import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useSupportChat } from '../../hooks/useSupportChat'
import type { SupportChatMessage } from '../../hooks/useSupportChat'

interface Props {
  open: boolean
  onClose: () => void
}

export function SupportAssistantPanel({ open, onClose }: Props) {
  const { messages, streaming, error, send, cancel, clear } = useSupportChat()
  const [draft, setDraft] = useState('')
  const [expanded, setExpanded] = useState(false)
  const messagesRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    if (!open) return
    const list = messagesRef.current
    if (list) list.scrollTop = list.scrollHeight
  }, [messages, streaming, open])

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const value = draft
    setDraft('')
    await send(value)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (!streaming && draft.trim()) {
      const value = draft
      setDraft('')
      void send(value)
    }
  }

  return (
    <aside
      className={`assistant-panel assistant-panel--floating${expanded ? ' assistant-panel--expanded' : ''}`}
      aria-label="Support assistant"
      hidden={!open}
    >
      <div className="assistant-panel__header">
        <div className="assistant-panel__title">
          <span className="assistant-panel__badge" aria-hidden="true">✦</span>
          <span className="assistant-panel__eyebrow">Support assistant</span>
          {streaming && <span className="assistant-panel__status" aria-live="polite">Streaming…</span>}
        </div>
        <div className="assistant-panel__actions">
          <button
            type="button"
            className="button button--secondary assistant-panel__action-btn"
            onClick={clear}
            disabled={streaming}
          >
            Clear
          </button>
          <button
            type="button"
            className="button button--secondary assistant-panel__action-btn"
            onClick={() => setExpanded((value) => !value)}
            aria-pressed={expanded}
          >
            {expanded ? 'Compact' : 'Expand'}
          </button>
          <button type="button" className="button button--secondary assistant-panel__action-btn" onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      <div
        ref={messagesRef}
        className="assistant-panel__messages"
        aria-label="Assistant messages"
        aria-live="polite"
      >
        {messages.length === 0 && (
          <div className="assistant-panel__empty">
            <p className="assistant-panel__empty-title">How can we help?</p>
            <p className="assistant-panel__empty-copy">Ask a question and I’ll help you troubleshoot or point you to the right ticket.</p>
          </div>
        )}
        {messages.map((m: SupportChatMessage, i) => (
          <article key={m.id} className={`assistant-msg assistant-msg--${m.role}`}>
            <span className="assistant-msg__role">{m.role === 'user' ? 'You' : 'Assistant'}</span>
            {m.role === 'assistant' ? (
              m.content ? (
                <div className="assistant-msg__markdown">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                </div>
              ) : (
                streaming && i === messages.length - 1 && (
                  <p className="assistant-msg__typing" aria-label="Assistant is typing">…</p>
                )
              )
            ) : (
              <p className="assistant-msg__content">{m.content}</p>
            )}
          </article>
        ))}
      </div>

      {error && <p className="field__error assistant-panel__error" role="alert">{error}</p>}

      <form className="assistant-panel__form" onSubmit={handleSubmit}>
        <label className="sr-only" htmlFor="assistant-input">Message</label>
        <div className="assistant-panel__composer-row">
          <textarea
            id="assistant-input"
            className="field__input assistant-panel__input"
            rows={2}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={streaming}
            placeholder="Ask the support assistant…"
          />
          <div className="assistant-panel__form-actions">
            {streaming && (
              <button type="button" className="button button--secondary assistant-panel__send-btn" onClick={cancel}>
                Cancel
              </button>
            )}
            <button
              type="submit"
              className="button button--primary assistant-panel__send-btn"
              disabled={streaming || !draft.trim()}
            >
              {streaming ? 'Sending…' : 'Send'}
            </button>
          </div>
        </div>
        <p className="assistant-panel__composer-hint">Enter to send · Shift+Enter for a new line</p>
      </form>
    </aside>
  )
}
