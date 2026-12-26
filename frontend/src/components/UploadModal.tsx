'use client'

import React, { useState } from 'react'
import { analysisService, AuthOpts } from '@/lib/analysisService'
import { UploadedDataset } from '@/lib/types'
import { DataTable } from './DataTable'
import styles from './InsightsModal.module.css'

interface UploadModalProps {
  isOpen: boolean
  onClose: () => void
  authOpts: AuthOpts
}

export const UploadModal = ({ isOpen, onClose, authOpts }: UploadModalProps) => {
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [result, setResult] = useState<UploadedDataset | null>(null)
  const [error, setError] = useState<string | null>(null)

  if (!isOpen) return null

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      const res = await analysisService.uploadCsv(file, authOpts)
      setResult(res)
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      setError(detail || 'Failed to upload CSV dataset.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modalContent} onClick={(e) => e.stopPropagation()} style={{ maxWidth: '820px' }}>
        <div className={styles.header}>
          <div className={styles.titleGroup}>
            <h3>Upload CSV Dataset (Isolated Sandbox DB)</h3>
          </div>
          <button type="button" className={styles.closeBtn} onClick={onClose}>
            ✕
          </button>
        </div>

        <div className={styles.body}>
          <p style={{ color: '#94a3b8', fontSize: '0.82rem' }}>
            Upload a UTF-8 CSV (up to 5 MB). It is stored in an isolated <code>uploads.db</code> SQLite table without modifying the centralized company database.
          </p>

          <form onSubmit={handleUpload} style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
            <input
              type="file"
              accept=".csv"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              style={{ color: '#e2e8f0', fontSize: '12px' }}
            />
            <button
              type="submit"
              disabled={!file || uploading}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: 'none',
                background: '#0ea5e9',
                color: '#ffffff',
                fontSize: '12px',
                fontWeight: 600,
                cursor: !file || uploading ? 'not-allowed' : 'pointer',
              }}
            >
              {uploading ? 'Uploading...' : 'Upload & Preview'}
            </button>
          </form>

          {error && <div style={{ color: '#f87171', fontSize: '0.85rem' }}>{error}</div>}

          {result && (
            <div>
              <div className={styles.summaryBanner}>
                <span className={styles.aiTag}>Ingested Successfully</span>
                <p>
                  Table <code>{result.table_name}</code> in <code>{result.database}</code> ({result.row_count} rows,{' '}
                  {result.columns.length} columns)
                </p>
              </div>
              <DataTable columns={result.columns} rows={result.preview} />
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
