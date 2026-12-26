'use client'

import React, { useCallback, useEffect, useState } from 'react'
import { analysisService, AuthOpts } from '@/lib/analysisService'
import { GlossaryTerm } from '@/lib/types'
import styles from './InsightsModal.module.css'

interface GlossaryModalProps {
  isOpen: boolean
  onClose: () => void
  authOpts: AuthOpts
}

export const GlossaryModal = ({ isOpen, onClose, authOpts }: GlossaryModalProps) => {
  const [terms, setTerms] = useState<GlossaryTerm[]>([])
  const [loading, setLoading] = useState(false)
  const [term, setTerm] = useState('')
  const [sqlDef, setSqlDef] = useState('')
  const [description, setDescription] = useState('')
  const [exampleSql, setExampleSql] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadTerms = useCallback(async () => {
    setLoading(true)
    try {
      const data = await analysisService.getGlossary()
      setTerms(data)
    } catch {
      setError('Failed to load business glossary.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (isOpen) loadTerms()
  }, [isOpen, loadTerms])

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!term.trim() || !sqlDef.trim() || !description.trim()) return
    setSaving(true)
    setError(null)
    try {
      await analysisService.saveGlossaryTerm(
        {
          term: term.trim(),
          sql_definition: sqlDef.trim(),
          description: description.trim(),
          example_sql: exampleSql.trim() || undefined,
        },
        authOpts,
      )
      setTerm('')
      setSqlDef('')
      setDescription('')
      setExampleSql('')
      await loadTerms()
    } catch {
      setError('Could not save glossary term.')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: number) => {
    try {
      await analysisService.deleteGlossaryTerm(id)
      setTerms((prev) => prev.filter((t) => t.id !== id))
    } catch {
      setError('Could not delete glossary term.')
    }
  }

  if (!isOpen) return null

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modalContent} onClick={(e) => e.stopPropagation()} style={{ maxWidth: '820px' }}>
        <div className={styles.header}>
          <div className={styles.titleGroup}>
            <h3>Semantic Layer · Business Glossary</h3>
          </div>
          <button type="button" className={styles.closeBtn} onClick={onClose}>
            ✕
          </button>
        </div>

        <div className={styles.body}>
          <p style={{ fontSize: '0.82rem', color: '#94a3b8' }}>
            Metric definitions and verified SQL examples below are automatically injected into the AI SQL Analyst prompt so every query follows your business rules.
          </p>

          {error && <div style={{ color: '#f87171', fontSize: '0.85rem' }}>{error}</div>}

          <form
            onSubmit={handleSave}
            style={{
              display: 'grid',
              gridTemplateColumns: '1fr 1fr',
              gap: '10px',
              background: '#1e293b',
              padding: '14px',
              borderRadius: '8px',
              border: '1px solid #334155',
            }}
          >
            <input
              type="text"
              placeholder="Metric name (e.g. Net Revenue)"
              value={term}
              onChange={(e) => setTerm(e.target.value)}
              required
              style={{ padding: '8px', borderRadius: '6px', border: '1px solid #475569', background: '#0f172a', color: '#f8fafc', fontSize: '12px' }}
            />
            <input
              type="text"
              placeholder="SQL definition (e.g. SUM(total_amount) WHERE status='Completed')"
              value={sqlDef}
              onChange={(e) => setSqlDef(e.target.value)}
              required
              style={{ padding: '8px', borderRadius: '6px', border: '1px solid #475569', background: '#0f172a', color: '#f8fafc', fontSize: '12px', fontFamily: 'monospace' }}
            />
            <input
              type="text"
              placeholder="Plain English description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
              style={{ padding: '8px', borderRadius: '6px', border: '1px solid #475569', background: '#0f172a', color: '#f8fafc', fontSize: '12px' }}
            />
            <input
              type="text"
              placeholder="Optional example SQL query"
              value={exampleSql}
              onChange={(e) => setExampleSql(e.target.value)}
              style={{ padding: '8px', borderRadius: '6px', border: '1px solid #475569', background: '#0f172a', color: '#f8fafc', fontSize: '12px', fontFamily: 'monospace' }}
            />
            <div style={{ gridColumn: '1 / -1', display: 'flex', justifyContent: 'flex-end' }}>
              <button
                type="submit"
                disabled={saving}
                style={{
                  padding: '6px 14px',
                  borderRadius: '6px',
                  border: 'none',
                  background: '#0ea5e9',
                  color: '#ffffff',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                {saving ? 'Saving...' : 'Save Definition'}
              </button>
            </div>
          </form>

          {loading ? (
            <div className={styles.loading}>Loading definitions...</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {terms.map((t) => (
                <div
                  key={t.id}
                  style={{
                    background: '#1e293b',
                    border: '1px solid #334155',
                    borderRadius: '8px',
                    padding: '12px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong style={{ color: '#38bdf8', fontSize: '0.9rem' }}>{t.term}</strong>
                    <button
                      type="button"
                      onClick={() => handleDelete(t.id)}
                      style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: '12px' }}
                    >
                      Delete
                    </button>
                  </div>
                  <p style={{ color: '#cbd5e1', fontSize: '0.82rem', margin: '4px 0' }}>{t.description}</p>
                  <code style={{ display: 'block', background: '#0b1120', padding: '6px 8px', borderRadius: '4px', color: '#a5f3fc', fontSize: '11px' }}>
                    {t.sql_definition}
                  </code>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
