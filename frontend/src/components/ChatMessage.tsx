'use client'

import React, { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ChartSpec, Chat, QueryRunResult } from '@/lib/types'
import { DataTable } from './DataTable'
import { InlineChart } from './InlineChart'
import styles from './ChatMessage.module.css'

interface ChatMessageProps {
  chat: Chat
  isLoading?: boolean
  streamStep?: string | null
  onFollowUp?: (question: string) => void
  onRunSql?: (sql: string, question: string) => Promise<QueryRunResult>
  onUpdateResult?: (chatId: string, result: QueryRunResult) => void
  onPinChart?: (spec: ChartSpec, sql?: string | null) => Promise<void>
  onFeedback?: (rating: 1 | -1, messageId?: string | null) => Promise<void>
  onShare?: (chat: Chat) => Promise<string | null>
}

export const ChatMessage = ({
  chat,
  isLoading,
  streamStep,
  onFollowUp,
  onRunSql,
  onUpdateResult,
  onPinChart,
  onFeedback,
  onShare,
}: ChatMessageProps) => {
  const [copied, setCopied] = useState(false)
  const [shareLabel, setShareLabel] = useState<string>('Share')
  const [copiedBlockKey, setCopiedBlockKey] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<1 | -1 | null>(null)
  const [editingSql, setEditingSql] = useState(false)
  const [sqlDraft, setSqlDraft] = useState(chat.sql || '')
  const [sqlRunning, setSqlRunning] = useState(false)
  const [sqlError, setSqlError] = useState<string | null>(null)

  const handleCopy = async () => {
    try {
      await navigator.clipboard?.writeText(chat.response)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (err) {
      console.error('Failed to copy response:', err)
    }
  }

  const handleShare = async () => {
    if (onShare) {
      try {
        const shareUrl = await onShare(chat)
        if (shareUrl) {
          await navigator.clipboard?.writeText(shareUrl)
          setShareLabel('Link copied!')
          setTimeout(() => setShareLabel('Share'), 2500)
          return
        }
      } catch (err) {
        console.error('Failed to create share link:', err)
      }
    }
    const shareText = `Question: ${chat.message}\n\n${chat.response}`
    try {
      await navigator.clipboard?.writeText(shareText)
      setShareLabel('Copied!')
      setTimeout(() => setShareLabel('Share'), 2000)
    } catch {
      // ignore
    }
  }

  const handleCopyCode = async (codeStr: string, blockKey: string) => {
    try {
      await navigator.clipboard?.writeText(codeStr)
      setCopiedBlockKey(blockKey)
      setTimeout(() => setCopiedBlockKey(null), 2000)
    } catch (err) {
      console.error('Failed to copy code:', err)
    }
  }

  const handleRunEditedSql = async () => {
    if (!onRunSql || !sqlDraft.trim()) return
    setSqlRunning(true)
    setSqlError(null)
    try {
      const result = await onRunSql(sqlDraft, chat.message)
      onUpdateResult?.(chat.id, result)
      setEditingSql(false)
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } }; message?: string })?.response?.data?.detail
      setSqlError(detail || (err as Error)?.message || 'Query failed.')
    } finally {
      setSqlRunning(false)
    }
  }

  const handleRate = async (rating: 1 | -1) => {
    setFeedback(rating)
    await onFeedback?.(rating, chat.messageId)
  }

  return (
    <div className={`${styles.thread} fade-in`}>
      {/* User Question */}
      {chat.message && (
        <div className={styles.questionBlock}>
          <div className={styles.questionAvatar}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 12c2.7 0 4.8-2.1 4.8-4.8S14.7 2.4 12 2.4 7.2 4.5 7.2 7.2 9.3 12 12 12zm0 2.4c-3.2 0-9.6 1.6-9.6 4.8v2.4h19.2v-2.4c0-3.2-6.4-4.8-9.6-4.8z" />
            </svg>
          </div>
          <div className={styles.questionContent}>
            <span className={styles.questionLabel}>You</span>
            <p className={styles.questionText}>{chat.message}</p>
            <span className={styles.timestamp}>
              {new Date(chat.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </span>
          </div>
        </div>
      )}

      {/* AI Answer */}
      <div className={styles.answerBlock}>
        <div className={styles.answerAvatar}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
            <path d="M12 2L14.5 9.5H22L16 14L18.5 21.5L12 17L5.5 21.5L8 14L2 9.5H9.5L12 2Z" />
          </svg>
        </div>
        <div className={styles.answerContent}>
          <span className={styles.answerLabel}>
            SQL Analyst{chat.role ? ` · ${chat.role.replace('_', ' ')}` : ''}
          </span>

          {isLoading ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', padding: '6px 0' }}>
              <div className={styles.loadingIndicator}>
                <span className={styles.loadingDot} />
                <span className={styles.loadingDot} />
                <span className={styles.loadingDot} />
              </div>
              {streamStep && (
                <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                  {streamStep}
                </span>
              )}
            </div>
          ) : (
            <div className={styles.answerText}>
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code({ node, className, children, ...props }) {
                    const match = /language-(\w+)/.exec(className || '')
                    const codeString = String(children).replace(/\n$/, '')
                    const isInline = !match && !String(children).includes('\n')
                    const blockKey = `${node?.position?.start?.line ?? 0}-${node?.position?.start?.column ?? 0}-${codeString.slice(0, 12)}`

                    if (!isInline) {
                      const language = match ? match[1].toUpperCase() : 'SQL'
                      return (
                        <div className={styles.codeBlock}>
                          <div className={styles.codeHeader}>
                            <span>{language}</span>
                            <div style={{ display: 'flex', gap: '6px' }}>
                              {language === 'SQL' && onRunSql && (
                                <button
                                  type="button"
                                  className={styles.codeCopyBtn}
                                  onClick={() => {
                                    setSqlDraft(chat.sql || codeString)
                                    setEditingSql((v) => !v)
                                  }}
                                >
                                  {editingSql ? 'Close Editor' : 'Edit & Run'}
                                </button>
                              )}
                              <button
                                type="button"
                                className={styles.codeCopyBtn}
                                onClick={() => handleCopyCode(codeString, blockKey)}
                              >
                                {copiedBlockKey === blockKey ? 'Copied!' : 'Copy'}
                              </button>
                            </div>
                          </div>
                          <pre className={styles.codePre}>
                            <code className={className} {...props}>
                              {codeString}
                            </code>
                          </pre>
                        </div>
                      )
                    }

                    return (
                      <code className={styles.inlineCode} {...props}>
                        {children}
                      </code>
                    )
                  },
                  table: ({ ...props }) => (
                    <div className={styles.tableWrapper}>
                      <table className={styles.dataTable} {...props} />
                    </div>
                  ),
                  p: ({ ...props }) => <p className={styles.paragraph} {...props} />,
                  h1: ({ ...props }) => <h1 className={styles.heading1} {...props} />,
                  h2: ({ ...props }) => <h2 className={styles.heading2} {...props} />,
                  h3: ({ ...props }) => <h3 className={styles.heading3} {...props} />,
                  ul: ({ ...props }) => <ul className={styles.list} {...props} />,
                  ol: ({ ...props }) => <ol className={styles.orderedList} {...props} />,
                  li: ({ ...props }) => <li className={styles.listItem} {...props} />,
                }}
              >
                {chat.response}
              </ReactMarkdown>

              {/* Inline Editable SQL Runner */}
              {editingSql && onRunSql && (
                <div
                  style={{
                    background: '#0f172a',
                    border: '1px solid #334155',
                    borderRadius: '8px',
                    padding: '10px',
                    marginTop: '6px',
                  }}
                >
                  <textarea
                    value={sqlDraft}
                    onChange={(e) => setSqlDraft(e.target.value)}
                    rows={4}
                    style={{
                      width: '100%',
                      background: '#0b1120',
                      color: '#f8fafc',
                      border: '1px solid #334155',
                      borderRadius: '6px',
                      padding: '8px',
                      fontFamily: 'monospace',
                      fontSize: '12px',
                      outline: 'none',
                      resize: 'vertical',
                    }}
                  />
                  {sqlError && (
                    <p style={{ color: '#f87171', fontSize: '12px', marginTop: '6px' }}>
                      {sqlError}
                    </p>
                  )}
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '8px' }}>
                    <button
                      type="button"
                      onClick={() => setEditingSql(false)}
                      style={{
                        padding: '4px 10px',
                        borderRadius: '6px',
                        border: '1px solid #475569',
                        background: 'transparent',
                        color: '#cbd5e1',
                        fontSize: '12px',
                        cursor: 'pointer',
                      }}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      disabled={sqlRunning}
                      onClick={handleRunEditedSql}
                      style={{
                        padding: '4px 12px',
                        borderRadius: '6px',
                        border: 'none',
                        background: '#0ea5e9',
                        color: '#ffffff',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: sqlRunning ? 'not-allowed' : 'pointer',
                      }}
                    >
                      {sqlRunning ? 'Running...' : 'Run Query'}
                    </button>
                  </div>
                </div>
              )}

              {/* Interactive Inline Chart */}
              {chat.chartSpec && (
                <InlineChart
                  spec={chat.chartSpec}
                  onPin={onPinChart ? (spec) => onPinChart(spec, chat.sql) : undefined}
                />
              )}

              {/* Structured Sortable Table + CSV/JSON Export */}
              {chat.columns && chat.columns.length > 0 && chat.rows && chat.rows.length > 0 && (
                <DataTable
                  columns={chat.columns}
                  rows={chat.rows}
                  executionMs={chat.executionMs}
                />
              )}

              {/* Dynamic Follow-Up Chips */}
              {chat.followUps && chat.followUps.length > 0 && onFollowUp && (
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', marginTop: '10px' }}>
                  {chat.followUps.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => onFollowUp(q)}
                      style={{
                        padding: '5px 10px',
                        borderRadius: '16px',
                        border: '1px solid var(--border-color)',
                        background: 'var(--bg-card)',
                        color: 'var(--text-secondary)',
                        fontSize: '12px',
                        cursor: 'pointer',
                      }}
                    >
                      ↗ {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {!isLoading && (
            <div className={styles.answerFooter}>
              <button type="button" className={styles.actionBtn} onClick={handleCopy}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
                  <path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1" />
                </svg>
                {copied ? 'Copied!' : 'Copy'}
              </button>
              <button type="button" className={styles.actionBtn} onClick={handleShare}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="18" cy="5" r="3" />
                  <circle cx="6" cy="12" r="3" />
                  <circle cx="18" cy="19" r="3" />
                  <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
                  <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
                </svg>
                {shareLabel}
              </button>
              {onFeedback && (
                <>
                  <button
                    type="button"
                    className={styles.actionBtn}
                    title="Helpful answer"
                    onClick={() => handleRate(1)}
                    style={{ color: feedback === 1 ? 'var(--accent-teal-dark)' : undefined }}
                  >
                    👍
                  </button>
                  <button
                    type="button"
                    className={styles.actionBtn}
                    title="Needs improvement"
                    onClick={() => handleRate(-1)}
                    style={{ color: feedback === -1 ? '#ef4444' : undefined }}
                  >
                    👎
                  </button>
                </>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
