'use client'

import { useRef, useEffect, useState, useMemo, useCallback } from 'react'
import { useAuth, useUser } from '@clerk/nextjs'
import { useAnalystChat, useTheme, useUserProfile } from '@/lib/hooks'
import { analysisService } from '@/lib/analysisService'
import { ChartSpec, Chat } from '@/lib/types'
import { ChatInterface } from '@/components/ChatInterface'
import { ChatMessage } from '@/components/ChatMessage'
import { Sidebar } from '@/components/Sidebar'
import { SchemaModal } from '@/components/SchemaModal'
import { InsightsModal } from '@/components/InsightsModal'
import { GlossaryModal } from '@/components/GlossaryModal'
import { AdminModal } from '@/components/AdminModal'
import { UploadModal } from '@/components/UploadModal'
import styles from './page.module.css'

export default function Home() {
  const { user, isSignedIn } = useUser()
  const { getToken } = useAuth()
  const userEmail = user?.primaryEmailAddress?.emailAddress
  const { theme, toggleTheme } = useTheme()

  const { profile, demoRole, setDemoRole } = useUserProfile(userEmail, getToken)
  const effectiveDemoRole = profile?.demo_mode ? demoRole || profile.role : null

  const {
    chats,
    pendingMessage,
    streamStep,
    loading,
    error,
    sessionId,
    userSessions,
    historySearch,
    setHistorySearch,
    sendMessage,
    stopGeneration,
    updateChatResult,
    selectSession,
    clearChats,
    refreshUserHistory,
    renameSession,
    deleteSession,
  } = useAnalystChat(userEmail, getToken, effectiveDemoRole)

  const messagesEndRef = useRef<HTMLDivElement>(null)
  const [activeModal, setActiveModal] = useState<'none' | 'database' | 'insights' | 'glossary' | 'admin' | 'upload'>('none')

  const authOpts = useMemo(
    () => ({
      userEmail: userEmail || 'guest',
      demoRole: effectiveDemoRole,
    }),
    [userEmail, effectiveDemoRole],
  )

  useEffect(() => {
    if (chats.length > 0 || pendingMessage) {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
    }
  }, [chats, pendingMessage])

  const handleSearchHistory = useCallback(
    (q: string) => {
      setHistorySearch(q)
      refreshUserHistory(q)
    },
    [setHistorySearch, refreshUserHistory],
  )

  const handlePinChart = useCallback(
    async (spec: ChartSpec, sql?: string | null) => {
      const token = await getToken().catch(() => null)
      await analysisService.pinChart(spec, sql, { ...authOpts, authToken: token })
    },
    [authOpts, getToken],
  )

  const handleFeedback = useCallback(
    async (rating: 1 | -1, messageId?: string | null) => {
      const token = await getToken().catch(() => null)
      await analysisService.submitFeedback(rating, sessionId, messageId || undefined, {
        ...authOpts,
        authToken: token,
      })
    },
    [authOpts, getToken, sessionId],
  )

  const handleRunSql = useCallback(
    async (sql: string, question: string) => {
      const token = await getToken().catch(() => null)
      return analysisService.runSql(sql, question, { ...authOpts, authToken: token })
    },
    [authOpts, getToken],
  )

  const handleShare = useCallback(
    async (chat: Chat): Promise<string | null> => {
      const token = await getToken().catch(() => null)
      const res = await analysisService.createShare(
        {
          title: chat.message.slice(0, 80) || 'SQL Insight Report',
          question: chat.message,
          answer: chat.response,
          sql_query: chat.sql,
          columns: chat.columns || [],
          rows: chat.rows || [],
          chart: chat.chartSpec || null,
        },
        { ...authOpts, authToken: token },
      )
      return `${window.location.origin}/share/${res.share_id}`
    },
    [authOpts, getToken],
  )

  const isEmpty = chats.length === 0 && !pendingMessage
  const activeView = activeModal === 'none' ? 'home' : activeModal
  const firstQuestion = chats[0]?.message || pendingMessage || ''

  return (
    <div className={styles.layout}>
      <Sidebar
        profile={profile}
        demoRole={effectiveDemoRole}
        onChangeDemoRole={setDemoRole}
        theme={theme}
        onToggleTheme={toggleTheme}
        userSessions={userSessions}
        historySearch={historySearch}
        onSearchHistory={handleSearchHistory}
        activeChatId={sessionId}
        activeView={activeView}
        onNewChat={clearChats}
        onSelectChat={selectSession}
        onRenameSession={renameSession}
        onDeleteSession={deleteSession}
        onOpenDatabase={() => setActiveModal('database')}
        onOpenInsights={() => setActiveModal('insights')}
        onOpenGlossary={() => setActiveModal('glossary')}
        onOpenAdmin={() => setActiveModal('admin')}
        onOpenUpload={() => setActiveModal('upload')}
      />

      <main className={styles.main}>
        <header className={styles.topBar}>
          <div className={styles.topBarLeft}>
            {!isEmpty && (
              <h2 className={styles.threadTitle}>
                {firstQuestion.slice(0, 50)}
                {firstQuestion.length > 50 ? '...' : ''}
              </h2>
            )}
          </div>
          <div className={styles.topBarRight}>
            {!isSignedIn && chats.length >= 3 && (
              <span style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                Sign in from the sidebar to sync history across devices
              </span>
            )}
            {!isEmpty && (
              <button type="button" onClick={clearChats} className={styles.newThreadBtn} id="clear-btn">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
                  <line x1="12" y1="5" x2="12" y2="19" />
                  <line x1="5" y1="12" x2="19" y2="12" />
                </svg>
                New thread
              </button>
            )}
          </div>
        </header>

        <div className={`${styles.content} ${isEmpty ? styles.contentCentered : styles.contentScrollable}`}>
          {!isEmpty && (
            <div className={styles.messages}>
              <div className={styles.messagesInner}>
                {chats.map((chat) => (
                  <ChatMessage
                    key={chat.id}
                    chat={chat}
                    onFollowUp={(q) => {
                      sendMessage(q).catch(() => undefined)
                    }}
                    onRunSql={handleRunSql}
                    onUpdateResult={updateChatResult}
                    onPinChart={handlePinChart}
                    onFeedback={handleFeedback}
                    onShare={handleShare}
                  />
                ))}
                {loading && (
                  <ChatMessage
                    key="loading"
                    chat={{
                      id: 'loading',
                      message: pendingMessage || '',
                      response: '',
                      timestamp: new Date(),
                    }}
                    isLoading
                    streamStep={streamStep}
                  />
                )}
                <div ref={messagesEndRef} />
              </div>
            </div>
          )}

          <div className={`${styles.inputWrapper} ${isEmpty ? styles.inputWrapperCentered : styles.inputWrapperBottom}`}>
            <ChatInterface
              onSendMessage={async (msg) => {
                await sendMessage(msg)
              }}
              onStop={stopGeneration}
              loading={loading}
              error={error}
              isEmpty={isEmpty}
              roleLabel={profile?.role_label || 'Business Analyst'}
              suggestedQueries={profile?.suggested_prompts}
            />
            {!isEmpty && (
              <p className={styles.disclaimer}>
                SQL Analyst enforces read-only RBAC access. Verify important insights before sharing.
              </p>
            )}
          </div>
        </div>
      </main>

      <SchemaModal
        isOpen={activeModal === 'database'}
        onClose={() => setActiveModal('none')}
        authOpts={authOpts}
        onAskTable={(tbl) => {
          sendMessage(`Summarize the data and key metrics in the ${tbl} table`).catch(() => undefined)
        }}
      />

      <InsightsModal
        isOpen={activeModal === 'insights'}
        onClose={() => setActiveModal('none')}
        authOpts={authOpts}
      />

      <GlossaryModal
        isOpen={activeModal === 'glossary'}
        onClose={() => setActiveModal('none')}
        authOpts={authOpts}
      />

      <AdminModal
        isOpen={activeModal === 'admin'}
        onClose={() => setActiveModal('none')}
        authOpts={authOpts}
        profile={profile}
      />

      <UploadModal
        isOpen={activeModal === 'upload'}
        onClose={() => setActiveModal('none')}
        authOpts={authOpts}
      />
    </div>
  )
}
