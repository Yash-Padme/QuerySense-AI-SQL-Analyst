'use client'

import React, { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import Link from 'next/link'
import { analysisService } from '@/lib/analysisService'
import { SharedReport } from '@/lib/types'
import { InlineChart } from '@/components/InlineChart'
import { DataTable } from '@/components/DataTable'

export default function ShareReportPage({ params }: { params: { id: string } }) {
  const [report, setReport] = useState<SharedReport | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    analysisService
      .getShare(params.id)
      .then((res) => setReport(res))
      .catch(() => setError('Shared report not found or has expired.'))
  }, [params.id])

  return (
    <div
      style={{
        height: '100vh',
        overflowY: 'auto',
        background: 'var(--bg-primary)',
        color: 'var(--text-primary)',
        padding: '32px 20px',
      }}
    >
      <div style={{ maxWidth: '860px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: '18px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span style={{ fontSize: '12px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--accent-teal-dark)' }}>
            Shared SQL Analyst Report
          </span>
          <Link href="/" style={{ fontSize: '13px', fontWeight: 500 }}>
            ← Back to Analyst
          </Link>
        </div>

        {error ? (
          <div style={{ padding: '24px', background: 'var(--bg-card)', borderRadius: '12px', border: '1px solid var(--border-color)' }}>
            {error}
          </div>
        ) : !report ? (
          <p style={{ color: 'var(--text-muted)' }}>Loading report...</p>
        ) : (
          <div
            style={{
              background: 'var(--bg-card)',
              border: '1px solid var(--border-color)',
              borderRadius: '14px',
              padding: '24px',
              display: 'flex',
              flexDirection: 'column',
              gap: '14px',
            }}
          >
            <h1 style={{ fontSize: '22px', fontWeight: 700 }}>{report.question || report.title}</h1>
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
              Snapshot created {new Date(report.created_at).toLocaleString()}
            </span>

            {report.sql_query && (
              <pre
                style={{
                  background: '#0f172a',
                  color: '#f8fafc',
                  padding: '12px',
                  borderRadius: '8px',
                  overflowX: 'auto',
                  fontSize: '12px',
                }}
              >
                <code>{report.sql_query}</code>
              </pre>
            )}

            <div style={{ lineHeight: 1.7, fontSize: '14px' }}>
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{report.answer}</ReactMarkdown>
            </div>

            {report.chart && <InlineChart spec={report.chart} />}

            {report.columns.length > 0 && report.rows.length > 0 && (
              <DataTable columns={report.columns} rows={report.rows} />
            )}
          </div>
        )}
      </div>
    </div>
  )
}
