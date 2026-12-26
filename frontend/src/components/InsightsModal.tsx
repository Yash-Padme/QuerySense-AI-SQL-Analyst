'use client'

import React, { useCallback, useEffect, useState } from 'react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  AreaChart,
  Area,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { analysisService, AuthOpts } from '@/lib/analysisService'
import { DynamicInsightsResponse, PinnedChart } from '@/lib/types'
import { InlineChart } from './InlineChart'
import styles from './InsightsModal.module.css'

const PIE_COLORS = ['#38bdf8', '#10b981', '#f59e0b', '#a78bfa', '#f43f5e', '#14b8a6']

interface InsightsModalProps {
  isOpen: boolean
  onClose: () => void
  authOpts: AuthOpts
}

export const InsightsModal = ({ isOpen, onClose, authOpts }: InsightsModalProps) => {
  const [data, setData] = useState<DynamicInsightsResponse | null>(null)
  const [pins, setPins] = useState<PinnedChart[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadAll = useCallback(
    async (forceRefresh = false) => {
      setLoading(true)
      setError(null)
      try {
        const [insightsRes, pinsRes] = await Promise.all([
          analysisService.getInsights(forceRefresh, authOpts),
          analysisService.getPins(authOpts).catch(() => [] as PinnedChart[]),
        ])
        setData(insightsRes)
        setPins(pinsRes)
      } catch (err) {
        console.error(err)
        setError('Failed to generate AI insights. Verify backend connectivity and your GROQ_API_KEY.')
      } finally {
        setLoading(false)
      }
    },
    [authOpts.demoRole, authOpts.userEmail], // eslint-disable-line react-hooks/exhaustive-deps
  )

  useEffect(() => {
    if (isOpen) loadAll(false)
  }, [isOpen, loadAll])

  const handleUnpin = async (id: number) => {
    try {
      await analysisService.deletePin(id, authOpts)
      setPins((prev) => prev.filter((p) => p.id !== id))
    } catch (err) {
      console.error('Failed to unpin chart:', err)
    }
  }

  if (!isOpen) return null

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modalContent} onClick={(e) => e.stopPropagation()} style={{ maxWidth: '960px' }}>
        <div className={styles.header}>
          <div className={styles.titleGroup}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" strokeWidth="2">
              <path d="M18 20V10M12 20V4M6 20v-6" />
            </svg>
            <h3>
              BI Insights Dashboard
              {data?.role_label ? ` · ${data.role_label}` : ''}
            </h3>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              type="button"
              onClick={() => loadAll(true)}
              disabled={loading}
              style={{
                background: '#1e293b',
                border: '1px solid #334155',
                color: '#e2e8f0',
                padding: '4px 10px',
                borderRadius: '6px',
                fontSize: '12px',
                cursor: loading ? 'not-allowed' : 'pointer',
              }}
            >
              {loading ? 'Refreshing...' : 'Refresh'}
            </button>
            <button type="button" className={styles.closeBtn} onClick={onClose} aria-label="Close insights modal">
              ✕
            </button>
          </div>
        </div>

        {loading ? (
          <div className={styles.loading}>
            <div className={styles.spinner} />
            <p>Analyzing role-scoped schema and generating dynamic BI insights...</p>
          </div>
        ) : error ? (
          <div className={styles.error}>{error}</div>
        ) : (
          <div className={styles.body}>
            {data?.summary && (
              <div className={styles.summaryBanner}>
                <span className={styles.aiTag}>AI Summary · {data.role_label || 'Scoped'}</span>
                <p>{data.summary}</p>
              </div>
            )}

            {data && data.kpis.length > 0 && (
              <div className={styles.kpiGrid}>
                {data.kpis.map((kpi, idx) => (
                  <div key={idx} className={styles.kpiCard}>
                    <span className={styles.kpiLabel}>{kpi.label}</span>
                    <span className={styles.kpiValue}>{kpi.value}</span>
                  </div>
                ))}
              </div>
            )}

            {data && data.charts.length > 0 && (
              <div className={styles.chartsGrid}>
                {data.charts.map((chart, idx) => (
                  <div key={idx} className={styles.chartCard}>
                    <h4>{chart.title}</h4>
                    <div style={{ width: '100%', height: 230 }}>
                      <ResponsiveContainer width="100%" height="100%">
                        {chart.type === 'area' ? (
                          <AreaChart data={chart.data}>
                            <defs>
                              <linearGradient id={`grad-${idx}`} x1="0" y1="0" x2="0" y2="1">
                                <stop offset="5%" stopColor="#10b981" stopOpacity={0.4} />
                                <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                              </linearGradient>
                            </defs>
                            <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.4} />
                            <XAxis dataKey="label" stroke="#94a3b8" fontSize={11} tickLine={false} />
                            <YAxis stroke="#94a3b8" fontSize={11} tickLine={false} />
                            <Tooltip contentStyle={{ background: '#0f172a', borderColor: '#334155', borderRadius: 6 }} />
                            <Area type="monotone" dataKey="value" stroke="#10b981" fill={`url(#grad-${idx})`} strokeWidth={2} />
                          </AreaChart>
                        ) : chart.type === 'line' ? (
                          <LineChart data={chart.data}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.4} />
                            <XAxis dataKey="label" stroke="#94a3b8" fontSize={11} tickLine={false} />
                            <YAxis stroke="#94a3b8" fontSize={11} tickLine={false} />
                            <Tooltip contentStyle={{ background: '#0f172a', borderColor: '#334155', borderRadius: 6 }} />
                            <Line type="monotone" dataKey="value" stroke="#38bdf8" strokeWidth={2} dot={{ r: 3 }} />
                          </LineChart>
                        ) : chart.type === 'pie' ? (
                          <PieChart>
                            <Tooltip contentStyle={{ background: '#0f172a', borderColor: '#334155', borderRadius: 6 }} />
                            <Pie data={chart.data} dataKey="value" nameKey="label" cx="50%" cy="50%" outerRadius={80} label>
                              {chart.data.map((_, cIdx) => (
                                <Cell key={cIdx} fill={PIE_COLORS[cIdx % PIE_COLORS.length]} />
                              ))}
                            </Pie>
                          </PieChart>
                        ) : (
                          <BarChart data={chart.data}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.4} />
                            <XAxis dataKey="label" stroke="#94a3b8" fontSize={11} tickLine={false} />
                            <YAxis stroke="#94a3b8" fontSize={11} tickLine={false} />
                            <Tooltip contentStyle={{ background: '#0f172a', borderColor: '#334155', borderRadius: 6 }} />
                            <Bar dataKey="value" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                          </BarChart>
                        )}
                      </ResponsiveContainer>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Pinned Charts from Chat */}
            {pins.length > 0 && (
              <div style={{ marginTop: '8px' }}>
                <h4 style={{ color: '#e2e8f0', fontSize: '0.9rem', marginBottom: '10px' }}>
                  Pinned from Chat ({pins.length})
                </h4>
                <div className={styles.chartsGrid}>
                  {pins.map((pin) => (
                    <div key={pin.id} className={styles.chartCard} style={{ position: 'relative' }}>
                      <button
                        type="button"
                        onClick={() => handleUnpin(pin.id)}
                        title="Unpin chart"
                        style={{
                          position: 'absolute',
                          top: '10px',
                          right: '10px',
                          background: 'transparent',
                          border: 'none',
                          color: '#94a3b8',
                          cursor: 'pointer',
                          fontSize: '12px',
                        }}
                      >
                        Remove
                      </button>
                      <InlineChart
                        height={200}
                        spec={{
                          title: pin.title,
                          type: pin.chart_type,
                          xKey: pin.x_key,
                          yKey: pin.y_key,
                          data: pin.data,
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
