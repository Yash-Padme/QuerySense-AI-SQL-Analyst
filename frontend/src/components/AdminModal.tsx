'use client'

import React, { useCallback, useEffect, useState } from 'react'
import { analysisService, AuthOpts } from '@/lib/analysisService'
import { AuditLogEntry, RoleId, UserProfile, UserRoleAssignment } from '@/lib/types'
import styles from './InsightsModal.module.css'

interface AdminModalProps {
  isOpen: boolean
  onClose: () => void
  authOpts: AuthOpts
  profile: UserProfile | null
}

export const AdminModal = ({ isOpen, onClose, authOpts, profile }: AdminModalProps) => {
  const [tab, setTab] = useState<'rbac' | 'audit'>('rbac')
  const [assignments, setAssignments] = useState<UserRoleAssignment[]>([])
  const [logs, setLogs] = useState<AuditLogEntry[]>([])
  const [emailInput, setEmailInput] = useState('')
  const [roleInput, setRoleInput] = useState<RoleId>('business_analyst')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const canManageRoles = Boolean(profile?.role === 'admin' || profile?.demo_mode)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const logsRes = await analysisService.getAuditLogs(authOpts)
      setLogs(logsRes)
      if (canManageRoles) {
        const rolesRes = await analysisService.getAdminRoles(authOpts)
        setAssignments(rolesRes)
      }
    } catch {
      setError('Failed to load RBAC / audit log records.')
    } finally {
      setLoading(false)
    }
  }, [authOpts.demoRole, authOpts.userEmail, canManageRoles]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (isOpen) loadData()
  }, [isOpen, loadData])

  const handleAssign = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!emailInput.trim()) return
    try {
      await analysisService.assignUserRole(emailInput.trim(), roleInput, authOpts)
      setEmailInput('')
      await loadData()
    } catch {
      setError('Failed to assign user role.')
    }
  }

  if (!isOpen) return null

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modalContent} onClick={(e) => e.stopPropagation()} style={{ maxWidth: '940px' }}>
        <div className={styles.header}>
          <div className={styles.titleGroup}>
            <h3>RBAC Permissions & Query Audit Logs</h3>
          </div>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <button
              type="button"
              onClick={() => setTab('rbac')}
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                border: '1px solid #334155',
                background: tab === 'rbac' ? '#0ea5e9' : 'transparent',
                color: '#f8fafc',
                fontSize: '12px',
                cursor: 'pointer',
              }}
            >
              Roles & Permissions
            </button>
            <button
              type="button"
              onClick={() => setTab('audit')}
              style={{
                padding: '4px 10px',
                borderRadius: '6px',
                border: '1px solid #334155',
                background: tab === 'audit' ? '#0ea5e9' : 'transparent',
                color: '#f8fafc',
                fontSize: '12px',
                cursor: 'pointer',
              }}
            >
              Audit Logs ({logs.length})
            </button>
            <button type="button" className={styles.closeBtn} onClick={onClose}>
              ✕
            </button>
          </div>
        </div>

        <div className={styles.body}>
          {error && <div style={{ color: '#f87171', fontSize: '0.85rem' }}>{error}</div>}

          {tab === 'rbac' ? (
            <>
              <div className={styles.kpiGrid}>
                {(profile?.available_roles || []).map((r) => (
                  <div key={r.id} className={styles.kpiCard}>
                    <span className={styles.kpiLabel}>{r.pg_role}</span>
                    <span style={{ color: '#f8fafc', fontWeight: 700, fontSize: '0.95rem' }}>{r.label}</span>
                    <span style={{ color: '#94a3b8', fontSize: '0.72rem', lineHeight: 1.35 }}>
                      {r.allowed_tables.join(', ')}
                    </span>
                  </div>
                ))}
              </div>

              {canManageRoles && (
                <form
                  onSubmit={handleAssign}
                  style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center', marginTop: '6px' }}
                >
                  <input
                    type="email"
                    placeholder="user@company.com"
                    value={emailInput}
                    onChange={(e) => setEmailInput(e.target.value)}
                    required
                    style={{
                      flex: 1,
                      minWidth: '200px',
                      padding: '8px',
                      borderRadius: '6px',
                      border: '1px solid #334155',
                      background: '#1e293b',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  />
                  <select
                    value={roleInput}
                    onChange={(e) => setRoleInput(e.target.value as RoleId)}
                    style={{
                      padding: '8px',
                      borderRadius: '6px',
                      border: '1px solid #334155',
                      background: '#1e293b',
                      color: '#f8fafc',
                      fontSize: '12px',
                    }}
                  >
                    {(profile?.available_roles || []).map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="submit"
                    style={{
                      padding: '8px 14px',
                      borderRadius: '6px',
                      border: 'none',
                      background: '#10b981',
                      color: '#ffffff',
                      fontSize: '12px',
                      fontWeight: 600,
                      cursor: 'pointer',
                    }}
                  >
                    Assign Role
                  </button>
                </form>
              )}

              {assignments.length > 0 && (
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px', color: '#e2e8f0' }}>
                    <thead>
                      <tr style={{ borderBottom: '1px solid #334155', textAlign: 'left', color: '#94a3b8' }}>
                        <th style={{ padding: '8px' }}>User Email</th>
                        <th style={{ padding: '8px' }}>Assigned Role</th>
                        <th style={{ padding: '8px' }}>Updated</th>
                      </tr>
                    </thead>
                    <tbody>
                      {assignments.map((a) => (
                        <tr key={a.user_email} style={{ borderBottom: '1px solid #1e293b' }}>
                          <td style={{ padding: '8px' }}>{a.user_email}</td>
                          <td style={{ padding: '8px', color: '#38bdf8' }}>{a.role}</td>
                          <td style={{ padding: '8px', color: '#94a3b8' }}>{new Date(a.updated_at).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          ) : loading ? (
            <div className={styles.loading}>Loading audit logs...</div>
          ) : logs.length === 0 ? (
            <p style={{ color: '#94a3b8', fontSize: '0.85rem' }}>No queries logged yet.</p>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '11px', color: '#e2e8f0' }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid #334155', textAlign: 'left', color: '#94a3b8' }}>
                    <th style={{ padding: '8px' }}>Time</th>
                    <th style={{ padding: '8px' }}>User / Role</th>
                    <th style={{ padding: '8px' }}>Status</th>
                    <th style={{ padding: '8px' }}>Rows / ms</th>
                    <th style={{ padding: '8px' }}>SQL</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((l) => (
                    <tr key={l.id} style={{ borderBottom: '1px solid #1e293b', verticalAlign: 'top' }}>
                      <td style={{ padding: '8px', whiteSpace: 'nowrap', color: '#94a3b8' }}>
                        {new Date(l.created_at).toLocaleTimeString()}
                      </td>
                      <td style={{ padding: '8px' }}>
                        <div>{l.user_email}</div>
                        <div style={{ color: '#38bdf8' }}>{l.role}</div>
                      </td>
                      <td style={{ padding: '8px' }}>
                        <span
                          style={{
                            padding: '2px 6px',
                            borderRadius: '4px',
                            background:
                              l.status === 'success'
                                ? 'rgba(16,185,129,0.2)'
                                : l.status === 'denied_rbac'
                                  ? 'rgba(245,158,11,0.2)'
                                  : 'rgba(239,68,68,0.2)',
                            color:
                              l.status === 'success'
                                ? '#34d399'
                                : l.status === 'denied_rbac'
                                  ? '#fbbf24'
                                  : '#f87171',
                          }}
                        >
                          {l.status}
                        </span>
                      </td>
                      <td style={{ padding: '8px', whiteSpace: 'nowrap' }}>
                        {l.row_count} / {l.execution_ms.toFixed(1)} ms
                      </td>
                      <td style={{ padding: '8px', fontFamily: 'monospace', maxWidth: '340px', wordBreak: 'break-word' }}>
                        {l.sql_query}
                        {l.error_message && (
                          <div style={{ color: '#f87171', marginTop: '4px' }}>{l.error_message}</div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
