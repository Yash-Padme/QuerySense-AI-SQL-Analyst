'use client'

import React, { memo } from 'react'
import { Handle, Position } from '@xyflow/react'
import { SchemaColumn } from '@/lib/types'

export interface SchemaTableNodeData {
  label: string
  dialect?: string
  kind?: 'table' | 'view'
  rowCount?: number
  columns: SchemaColumn[]
  onAskTable?: (tableName: string) => void
}

export const SchemaTableNode = memo(({ data }: { data: SchemaTableNodeData }) => {
  const displayName =
    data.dialect === 'postgresql' ? `public.${data.label}` : data.label
  const isView = data.kind === 'view'

  return (
    <div
      style={{
        background: '#0d1525',
        border: `1px solid ${isView ? '#0d9488' : '#1e293b'}`,
        borderRadius: '8px',
        minWidth: '250px',
        boxShadow: '0 10px 25px rgba(0, 0, 0, 0.7)',
        fontFamily: 'monospace',
        fontSize: '11px',
      }}
    >
      <Handle type="target" position={Position.Left} style={{ background: '#38bdf8', width: 7, height: 7 }} />
      <Handle type="source" position={Position.Right} style={{ background: '#818cf8', width: 7, height: 7 }} />

      <div
        style={{
          background: isView ? '#0f766e' : '#1d4ed8',
          padding: '7px 12px',
          fontWeight: 'bold',
          color: '#ffffff',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '8px',
          borderTopLeftRadius: '7px',
          borderTopRightRadius: '7px',
        }}
      >
        <span>{displayName}</span>
        <span style={{ opacity: 0.85, fontSize: '10px', fontWeight: 500 }}>
          {isView ? 'VIEW · ' : ''}
          {typeof data.rowCount === 'number' ? `${data.rowCount} rows` : `${data.columns.length} cols`}
        </span>
      </div>

      <div style={{ padding: '4px 0' }}>
        {data.columns.map((col, idx) => (
          <div
            key={col.name}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '4px 10px',
              borderBottom: idx === data.columns.length - 1 ? 'none' : '1px solid #172554',
              gap: '12px',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              {col.is_pk ? (
                <span title="Primary Key" style={{ color: '#fbbf24', fontSize: '10px' }}>
                  PK
                </span>
              ) : (
                <span style={{ opacity: 0.2 }}>•</span>
              )}
              <span
                style={{
                  color: col.is_pk ? '#fbbf24' : '#e2e8f0',
                  fontWeight: col.is_pk ? 600 : 400,
                }}
              >
                {col.name}
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              <span style={{ color: '#64748b', fontSize: '10px' }}>
                {col.type.toLowerCase()}
              </span>
              {!col.nullable && (
                <span
                  style={{
                    fontSize: '9px',
                    background: '#1e293b',
                    color: '#94a3b8',
                    padding: '1px 3px',
                    borderRadius: '3px',
                  }}
                >
                  NN
                </span>
              )}
            </div>
          </div>
        ))}
      </div>

      {data.onAskTable && (
        <button
          type="button"
          onClick={() => data.onAskTable?.(data.label)}
          style={{
            width: '100%',
            padding: '6px',
            background: '#172554',
            border: 'none',
            borderTop: '1px solid #1e293b',
            borderBottomLeftRadius: '7px',
            borderBottomRightRadius: '7px',
            color: '#38bdf8',
            fontSize: '10px',
            fontWeight: 600,
            cursor: 'pointer',
          }}
        >
          Ask AI about {data.label} →
        </button>
      )}
    </div>
  )
})

SchemaTableNode.displayName = 'SchemaTableNode'
