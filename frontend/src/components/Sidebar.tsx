'use client'

import React, { useState } from 'react'
import { SignInButton, UserButton, useUser, useClerk } from '@clerk/nextjs'
import { RoleId, UserProfile } from '@/lib/types'
import styles from './Sidebar.module.css'
import { StatusIndicator } from './StatusIndicator'

interface SidebarProps {
  profile: UserProfile | null
  demoRole: RoleId | null
  onChangeDemoRole: (role: RoleId) => void
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  userSessions?: Array<{ session_id: string; title: string }>
  historySearch: string
  onSearchHistory: (value: string) => void
  onNewChat: () => void
  onSelectChat?: (id: string) => void
  onRenameSession?: (sessionId: string, title: string) => void
  onDeleteSession?: (sessionId: string) => void
  activeChatId?: string
  onOpenDatabase?: () => void
  onOpenInsights?: () => void
  onOpenGlossary?: () => void
  onOpenAdmin?: () => void
  onOpenUpload?: () => void
  activeView?: 'home' | 'database' | 'insights' | 'glossary' | 'admin' | 'upload'
}

export const Sidebar = ({
  profile,
  demoRole,
  onChangeDemoRole,
  theme,
  onToggleTheme,
  userSessions,
  historySearch,
  onSearchHistory,
  onNewChat,
  onSelectChat,
  onRenameSession,
  onDeleteSession,
  activeChatId,
  onOpenDatabase,
  onOpenInsights,
  onOpenGlossary,
  onOpenAdmin,
  onOpenUpload,
  activeView = 'home',
}: SidebarProps) => {
  const { isSignedIn, user } = useUser()
  const { signOut } = useClerk()
  const [renamingId, setRenamingId] = useState<string | null>(null)
  const [renameDraft, setRenameDraft] = useState('')

  const hasUserSessions = Boolean(userSessions && userSessions.length > 0)
  const activeRoleId = demoRole || profile?.role || 'business_analyst'

  const commitRename = (sessionId: string) => {
    if (renameDraft.trim()) {
      onRenameSession?.(sessionId, renameDraft.trim())
    }
    setRenamingId(null)
  }

  return (
    <aside className={styles.sidebar}>
      {/* Logo */}
      <div className={styles.logo} style={{ justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <div className={styles.logoIcon}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <path
                d="M12 2L14.5 9.5H22L16 14L18.5 21.5L12 17L5.5 21.5L8 14L2 9.5H9.5L12 2Z"
                fill="currentColor"
                opacity="0.9"
              />
            </svg>
          </div>
          <span className={styles.logoText}>SQL Analyst</span>
        </div>
        <button
          type="button"
          onClick={onToggleTheme}
          title={`Switch to ${theme === 'light' ? 'dark' : 'light'} theme`}
          style={{
            background: 'transparent',
            border: '1px solid var(--border-color)',
            borderRadius: '6px',
            padding: '4px 7px',
            cursor: 'pointer',
            color: 'var(--text-secondary)',
            fontSize: '12px',
          }}
        >
          {theme === 'light' ? '🌙' : '☀️'}
        </button>
      </div>

      {/* RBAC Role Switcher (Demo mode only) / Role Badge */}
      {profile && (
        <div
          style={{
            marginBottom: '12px',
            padding: '8px 10px',
            borderRadius: '10px',
            border: '1px solid var(--border-color)',
            background: 'var(--bg-card)',
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: profile.demo_mode ? '6px' : 0,
            }}
          >
            <span style={{ fontSize: '10px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--text-muted)' }}>
              {profile.demo_mode ? 'Active Role (RBAC Demo)' : 'Assigned Role'}
            </span>
            <span style={{ fontSize: '10px', color: 'var(--accent-teal-dark)', fontWeight: 600 }}>
              {profile.allowed_tables.length} tables
            </span>
          </div>
          {profile.demo_mode ? (
            <select
              value={activeRoleId}
              onChange={(e) => onChangeDemoRole(e.target.value as RoleId)}
              aria-label="Select RBAC role"
              style={{
                width: '100%',
                padding: '5px 8px',
                borderRadius: '6px',
                border: '1px solid var(--border-color)',
                background: 'var(--bg-primary)',
                color: 'var(--text-primary)',
                fontSize: '12px',
                fontWeight: 600,
              }}
            >
              {profile.available_roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          ) : (
            <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)', marginTop: '2px' }}>
              {profile.role_label}
            </div>
          )}
        </div>
      )}

      {/* New Thread Button */}
      <button type="button" className={styles.newButton} onClick={onNewChat} id="new-thread-btn">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
          <path d="M12 5v14M5 12h14" strokeLinecap="round" />
        </svg>
        New Thread
      </button>

      {/* Navigation */}
      <nav className={styles.nav}>
        <div className={styles.navSection}>
          <button
            type="button"
            onClick={onNewChat}
            className={`${styles.navItem} ${activeView === 'home' ? styles.navItemActive : ''}`}
            id="nav-home"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z" strokeLinejoin="round" />
              <polyline points="9 22 9 12 15 12 15 22" />
            </svg>
            Home
          </button>

          <button
            type="button"
            onClick={onOpenDatabase}
            className={`${styles.navItem} ${activeView === 'database' ? styles.navItemActive : ''}`}
            id="nav-schema"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <ellipse cx="12" cy="5" rx="9" ry="3" />
              <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
              <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
            </svg>
            Schema (ER)
          </button>

          <button
            type="button"
            onClick={onOpenInsights}
            className={`${styles.navItem} ${activeView === 'insights' ? styles.navItemActive : ''}`}
            id="nav-insights"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M18 20V10M12 20V4M6 20v-6" />
            </svg>
            BI Insights
          </button>

          <button
            type="button"
            onClick={onOpenGlossary}
            className={`${styles.navItem} ${activeView === 'glossary' ? styles.navItemActive : ''}`}
            id="nav-glossary"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M4 19.5A2.5 2.5 0 016.5 17H20" />
              <path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z" />
            </svg>
            Glossary
          </button>

          <button
            type="button"
            onClick={onOpenUpload}
            className={`${styles.navItem} ${activeView === 'upload' ? styles.navItemActive : ''}`}
            id="nav-upload"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" />
              <polyline points="17 8 12 3 7 8" />
              <line x1="12" y1="3" x2="12" y2="15" />
            </svg>
            Upload CSV
          </button>

          <button
            type="button"
            onClick={onOpenAdmin}
            className={`${styles.navItem} ${activeView === 'admin' ? styles.navItemActive : ''}`}
            id="nav-admin"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            </svg>
            RBAC & Logs
          </button>
        </div>

        {/* Saved User Database Sessions + Search + Rename */}
        {isSignedIn && (
          <div className={styles.historySection}>
            <span className={styles.sectionLabel}>Saved History</span>
            <input
              type="text"
              placeholder="Search threads..."
              value={historySearch}
              onChange={(e) => onSearchHistory(e.target.value)}
              style={{
                width: '100%',
                marginBottom: '8px',
                padding: '5px 8px',
                borderRadius: '6px',
                border: '1px solid var(--border-color)',
                background: 'var(--bg-card)',
                color: 'var(--text-primary)',
                fontSize: '12px',
                outline: 'none',
              }}
            />
            {hasUserSessions ? (
              userSessions!.slice(0, 20).map((sess) => (
                <div
                  key={sess.session_id}
                  className={`${styles.historyItemWrapper} ${
                    activeChatId === sess.session_id ? styles.historyItemActive : ''
                  }`}
                >
                  {renamingId === sess.session_id ? (
                    <input
                      type="text"
                      value={renameDraft}
                      autoFocus
                      onChange={(e) => setRenameDraft(e.target.value)}
                      onBlur={() => commitRename(sess.session_id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') commitRename(sess.session_id)
                        if (e.key === 'Escape') setRenamingId(null)
                      }}
                      style={{
                        flex: 1,
                        margin: '4px',
                        padding: '4px 6px',
                        fontSize: '12px',
                        borderRadius: '4px',
                        border: '1px solid var(--accent-blue)',
                        background: 'var(--bg-card)',
                        color: 'var(--text-primary)',
                      }}
                    />
                  ) : (
                    <>
                      <button
                        type="button"
                        className={styles.historyItem}
                        onClick={() => onSelectChat?.(sess.session_id)}
                        id={`session-${sess.session_id}`}
                      >
                        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className={styles.historyIcon}>
                          <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h9a2 2 0 012 2v1" />
                        </svg>
                        <span className={styles.historyText}>{sess.title || sess.session_id}</span>
                      </button>

                      <button
                        type="button"
                        className={styles.deleteBtn}
                        title="Rename Session"
                        onClick={(e) => {
                          e.stopPropagation()
                          setRenameDraft(sess.title)
                          setRenamingId(sess.session_id)
                        }}
                      >
                        ✎
                      </button>

                      <button
                        type="button"
                        className={styles.deleteBtn}
                        title="Delete Session"
                        onClick={(e) => {
                          e.stopPropagation()
                          if (window.confirm('Do you want to delete this session?')) {
                            onDeleteSession?.(sess.session_id)
                          }
                        }}
                      >
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M3 6h18M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2" />
                        </svg>
                      </button>
                    </>
                  )}
                </div>
              ))
            ) : (
              <p style={{ fontSize: '12px', color: 'var(--text-muted)', padding: '4px 12px' }}>
                No matching threads.
              </p>
            )}
          </div>
        )}
      </nav>

      {/* Footer */}
      <div className={styles.footer}>
        {isSignedIn && user ? (
          <div className={styles.userCard}>
            <UserButton />
            <div className={styles.userInfo}>
              <span className={styles.userName}>{user.primaryEmailAddress?.emailAddress}</span>
              <span className={styles.userStatus}>{profile?.role_label || 'Analyst'}</span>
            </div>
            <button
              type="button"
              className={styles.logoutBtn}
              onClick={() => signOut({ redirectUrl: '/' })}
              title="Sign Out"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M9 21H5a2 2 0 01-2-2V5a2 2 0 012-2h4" />
                <polyline points="16 17 21 12 16 7" />
                <line x1="21" y1="12" x2="9" y2="12" />
              </svg>
            </button>
          </div>
        ) : (
          <SignInButton mode="modal">
            <button type="button" className={styles.loginBtn} id="sidebar-login-btn">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M15 3h4a2 2 0 012 2v14a2 2 0 01-2 2h-4" />
                <polyline points="10 17 15 12 10 7" />
                <line x1="15" y1="12" x2="3" y2="12" />
              </svg>
              Sign In / Register
            </button>
          </SignInButton>
        )}
        <StatusIndicator />
      </div>
    </aside>
  )
}
