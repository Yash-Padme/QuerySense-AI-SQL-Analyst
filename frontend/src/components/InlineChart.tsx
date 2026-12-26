'use client'

import React, { useState } from 'react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  AreaChart,
  Area,
  PieChart,
  Pie,
  Cell,
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts'
import { ChartSpec } from '@/lib/types'

const COLORS = ['#0ea5e9', '#10b981', '#f59e0b', '#8b5cf6', '#ef4444', '#ec4899', '#14b8a6', '#6366f1']

interface InlineChartProps {
  spec: ChartSpec
  onPin?: (spec: ChartSpec) => Promise<void> | void
  height?: number
}

export const InlineChart = ({ spec, onPin, height = 240 }: InlineChartProps) => {
  const [chartType, setChartType] = useState<ChartSpec['type']>(spec.type || 'bar')
  const [pinned, setPinned] = useState(false)

  const types: Array<ChartSpec['type']> = spec.availableTypes || ['bar', 'line', 'area', 'pie']

  const handlePin = async () => {
    if (!onPin) return
    await onPin({ ...spec, type: chartType })
    setPinned(true)
    setTimeout(() => setPinned(false), 2500)
  }

  return (
    <div
      style={{
        background: 'var(--bg-card)',
        border: '1px solid var(--border-color)',
        borderRadius: '10px',
        padding: '12px 14px',
        marginTop: '10px',
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '8px',
          marginBottom: '10px',
          flexWrap: 'wrap',
        }}
      >
        <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-primary)' }}>
          {spec.title}
        </span>

        <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap' }}>
          {types.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => setChartType(t)}
              style={{
                padding: '3px 8px',
                borderRadius: '6px',
                fontSize: '11px',
                fontWeight: 500,
                cursor: 'pointer',
                border: '1px solid var(--border-color)',
                background: chartType === t ? 'var(--accent-blue)' : 'transparent',
                color: chartType === t ? '#ffffff' : 'var(--text-secondary)',
                textTransform: 'capitalize',
              }}
            >
              {t}
            </button>
          ))}
          {onPin && (
            <button
              type="button"
              onClick={handlePin}
              style={{
                marginLeft: '4px',
                padding: '3px 8px',
                borderRadius: '6px',
                fontSize: '11px',
                fontWeight: 600,
                cursor: 'pointer',
                border: '1px solid var(--accent-teal)',
                background: pinned ? 'var(--accent-teal)' : 'transparent',
                color: pinned ? '#ffffff' : 'var(--accent-teal-dark)',
              }}
            >
              {pinned ? 'Pinned!' : 'Pin to BI'}
            </button>
          )}
        </div>
      </div>

      <div style={{ width: '100%', height }}>
        <ResponsiveContainer width="100%" height="100%">
          {chartType === 'area' ? (
            <AreaChart data={spec.data}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" opacity={0.5} />
              <XAxis dataKey={spec.xKey} stroke="var(--text-muted)" fontSize={11} tickLine={false} />
              <YAxis stroke="var(--text-muted)" fontSize={11} tickLine={false} />
              <Tooltip
                contentStyle={{
                  background: 'var(--bg-modal)',
                  borderColor: 'var(--border-color)',
                  color: 'var(--text-primary)',
                  borderRadius: 6,
                }}
              />
              <Area
                type="monotone"
                dataKey={spec.yKey}
                stroke="#10b981"
                fill="rgba(16, 185, 129, 0.25)"
                strokeWidth={2}
              />
            </AreaChart>
          ) : chartType === 'line' ? (
            <LineChart data={spec.data}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" opacity={0.5} />
              <XAxis dataKey={spec.xKey} stroke="var(--text-muted)" fontSize={11} tickLine={false} />
              <YAxis stroke="var(--text-muted)" fontSize={11} tickLine={false} />
              <Tooltip
                contentStyle={{
                  background: 'var(--bg-modal)',
                  borderColor: 'var(--border-color)',
                  color: 'var(--text-primary)',
                  borderRadius: 6,
                }}
              />
              <Line type="monotone" dataKey={spec.yKey} stroke="#0ea5e9" strokeWidth={2.5} dot={{ r: 3 }} />
            </LineChart>
          ) : chartType === 'pie' ? (
            <PieChart>
              <Tooltip
                contentStyle={{
                  background: 'var(--bg-modal)',
                  borderColor: 'var(--border-color)',
                  color: 'var(--text-primary)',
                  borderRadius: 6,
                }}
              />
              <Pie
                data={spec.data}
                dataKey={spec.yKey}
                nameKey={spec.xKey}
                cx="50%"
                cy="50%"
                outerRadius={Math.floor(height * 0.36)}
                label
              >
                {spec.data.map((_, idx) => (
                  <Cell key={`cell-${idx}`} fill={COLORS[idx % COLORS.length]} />
                ))}
              </Pie>
            </PieChart>
          ) : chartType === 'scatter' ? (
            <ScatterChart>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" opacity={0.5} />
              <XAxis dataKey={spec.xKey} name={spec.xKey} stroke="var(--text-muted)" fontSize={11} />
              <YAxis dataKey={spec.yKey} name={spec.yKey} stroke="var(--text-muted)" fontSize={11} />
              <Tooltip
                cursor={{ strokeDasharray: '3 3' }}
                contentStyle={{
                  background: 'var(--bg-modal)',
                  borderColor: 'var(--border-color)',
                  color: 'var(--text-primary)',
                  borderRadius: 6,
                }}
              />
              <Scatter data={spec.data} fill="#8b5cf6" />
            </ScatterChart>
          ) : (
            <BarChart data={spec.data}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" opacity={0.5} />
              <XAxis dataKey={spec.xKey} stroke="var(--text-muted)" fontSize={11} tickLine={false} />
              <YAxis stroke="var(--text-muted)" fontSize={11} tickLine={false} />
              <Tooltip
                contentStyle={{
                  background: 'var(--bg-modal)',
                  borderColor: 'var(--border-color)',
                  color: 'var(--text-primary)',
                  borderRadius: 6,
                }}
              />
              <Bar dataKey={spec.yKey} fill="#0ea5e9" radius={[4, 4, 0, 0]} />
            </BarChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  )
}
