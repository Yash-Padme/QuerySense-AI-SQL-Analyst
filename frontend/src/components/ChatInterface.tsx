'use client'

import { useState, useRef } from 'react'
import styles from './ChatInterface.module.css'

interface ChatInterfaceProps {
  onSendMessage: (message: string) => Promise<void>
  onStop?: () => void
  loading: boolean
  error: string | null
  isEmpty: boolean
  roleLabel?: string
  suggestedQueries?: string[]
}

const DEFAULT_SUGGESTED_QUERIES = [
  'Show total revenue by category',
  'What is the monthly order trend in 2024?',
  'Top 5 products by total units sold',
  'Show order count by customer country',
]

export const ChatInterface = ({
  onSendMessage,
  onStop,
  loading,
  error,
  isEmpty,
  roleLabel = 'Business Analyst',
  suggestedQueries,
}: ChatInterfaceProps) => {
  const [input, setInput] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const handleSubmit = async (e?: React.FormEvent) => {
    if (e) e.preventDefault()
    const trimmed = input.trim()
    if (!trimmed || loading) return

    try {
      await onSendMessage(trimmed)
      setInput('')
      if (textareaRef.current) {
        textareaRef.current.style.height = 'auto'
      }
    } catch (err) {
      console.error('Failed to send message:', err)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value)
    const textarea = e.target
    textarea.style.height = 'auto'
    textarea.style.height = Math.min(textarea.scrollHeight, 200) + 'px'
  }

  const handleSuggestion = (query: string) => {
    setInput(query)
    textareaRef.current?.focus()
  }

  const hasInput = input.trim().length > 0
  const queries = suggestedQueries && suggestedQueries.length > 0 ? suggestedQueries : DEFAULT_SUGGESTED_QUERIES

  return (
    <div className={`${styles.wrapper} ${isEmpty ? styles.centered : styles.bottom}`}>
      {isEmpty && (
        <div className={styles.hero}>
          <p className={styles.heroLabel}>Role: {roleLabel}</p>
          <h1 className={styles.heroTitle}>What do you want to know?</h1>
        </div>
      )}

      <div className={styles.inputBox}>
        <div className={styles.inputArea}>
          <textarea
            ref={textareaRef}
            value={input}
            onChange={handleInput}
            onKeyDown={handleKeyDown}
            placeholder="Ask me anything about your permitted database tables..."
            disabled={loading}
            className={styles.textarea}
            rows={1}
            id="chat-input"
          />
        </div>
        <div className={styles.inputToolbar}>
          <div className={styles.toolbarLeft}>
            <span className={`${styles.toolButton} ${styles.toolButtonLabel}`} id="agent-badge">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z" />
              </svg>
              SQL Agent · {roleLabel} · Read-Only
            </span>
          </div>
          <div className={styles.toolbarRight}>
            {loading && onStop ? (
              <button
                type="button"
                className={styles.sendButton}
                onClick={onStop}
                title="Stop generation"
                aria-label="Stop generation"
                style={{ background: '#ef4444', color: '#ffffff' }}
              >
                ■
              </button>
            ) : (
              <button
                type="button"
                className={`${styles.sendButton} ${hasInput && !loading ? styles.sendButtonActive : ''}`}
                onClick={() => handleSubmit()}
                disabled={!hasInput || loading}
                id="send-btn"
                aria-label="Send message"
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="22" y1="2" x2="11" y2="13" />
                  <polygon points="22 2 15 22 11 13 2 9 22 2" />
                </svg>
              </button>
            )}
          </div>
        </div>
      </div>

      {error && (
        <div className={styles.error} id="error-message">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          {error}
        </div>
      )}

      {isEmpty && (
        <div className={styles.suggestions}>
          {queries.map((query, i) => (
            <button
              key={query}
              type="button"
              className={styles.suggestionCard}
              onClick={() => handleSuggestion(query)}
              id={`suggestion-${i}`}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={styles.suggestionIcon}>
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
              <span>{query}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
