import { useCallback, useEffect, useRef, useState } from 'react'
import { requestChatStream } from '../api/aiApi'
import { isApiError } from '../api/client'
import type { ChatMessage } from '../types/api'

/** A chat bubble with a stable id for React list keys. */
export interface SupportChatMessage extends ChatMessage {
  id: string
}

export function useSupportChat() {
  const [messages, setMessages] = useState<SupportChatMessage[]>([])
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const controllerRef = useRef<AbortController | null>(null)
  const messageIdRef = useRef(0)

  const nextId = useCallback(() => {
    messageIdRef.current += 1
    return `chat-${messageIdRef.current}`
  }, [])

  const cancel = useCallback(() => {
    controllerRef.current?.abort()
    controllerRef.current = null
    setStreaming(false)
  }, [])

  const clear = useCallback(() => {
    cancel()
    setMessages([])
    setError(null)
  }, [cancel])

  const send = useCallback(async (content: string) => {
    const trimmed = content.trim()
    if (!trimmed || streaming) return
    const requestMessages: ChatMessage[] = [
      ...messages.map(({ role, content: text }) => ({ role, content: text })),
      { role: 'user', content: trimmed },
    ]
    setMessages([
      ...messages,
      { id: nextId(), role: 'user', content: trimmed },
      { id: nextId(), role: 'assistant', content: '' },
    ])
    setError(null)
    setStreaming(true)

    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller

    function appendChunk(chunk: string) {
      setMessages((current) => {
        const copy = [...current]
        const last = copy[copy.length - 1]
        if (!last || last.role !== 'assistant') return current
        copy[copy.length - 1] = { ...last, content: last.content + chunk }
        return copy
      })
    }

    try {
      const response = await requestChatStream({ messages: requestMessages }, controller.signal)

      if (!response.body) {
        const text = await response.text()
        if (text) appendChunk(text)
        return
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      try {
        while (true) {
          const { done, value } = await reader.read()
          if (done) break
          const chunk = decoder.decode(value, { stream: true })
          if (chunk) appendChunk(chunk)
        }
        const tail = decoder.decode()
        if (tail) appendChunk(tail)
      } finally {
        reader.releaseLock()
      }
    } catch (err) {
      if (controller.signal.aborted) return
      const message = isApiError(err) ? err.message : 'The assistant could not respond.'
      setError(message)
      setMessages((current) => {
        const copy = [...current]
        const last = copy[copy.length - 1]
        if (last && last.role === 'assistant' && !last.content) {
          copy[copy.length - 1] = { ...last, content: message }
        }
        return copy
      })
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null
        setStreaming(false)
      }
    }
  }, [messages, nextId, streaming])

  useEffect(() => () => controllerRef.current?.abort(), [])

  return { messages, streaming, error, send, cancel, clear }
}
