'use client'

import React, { useEffect, useState, useMemo, useCallback } from 'react'
import dagre from 'dagre'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  useNodesState,
  useEdgesState,
  MarkerType,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { analysisService, AuthOpts } from '@/lib/analysisService'
import { SchemaColumn, SchemaRelationship } from '@/lib/types'
import styles from './SchemaModal.module.css'
import { SchemaTableNode } from './SchemaTableNode'

interface SchemaModalProps {
  isOpen: boolean
  onClose: () => void
  authOpts: AuthOpts
  onAskTable?: (tableName: string) => void
}

function layoutWithDagre(nodes: Node[], edges: Edge[]): Node[] {
  const g = new dagre.graphlib.Graph()
  g.setDefaultEdgeLabel(() => ({}))
  g.setGraph({ rankdir: 'LR', nodesep: 60, ranksep: 100 })

  nodes.forEach((node) => {
    const colCount = ((node.data as { columns?: SchemaColumn[] })?.columns?.length) || 3
    g.setNode(node.id, { width: 265, height: 65 + colCount * 24 })
  })
  edges.forEach((edge) => {
    g.setEdge(edge.source, edge.target)
  })

  dagre.layout(g)

  return nodes.map((node) => {
    const pos = g.node(node.id)
    const colCount = ((node.data as { columns?: SchemaColumn[] })?.columns?.length) || 3
    return {
      ...node,
      position: {
        x: pos.x - 132,
        y: pos.y - (65 + colCount * 24) / 2,
      },
    }
  })
}

export const SchemaModal = ({ isOpen, onClose, authOpts, onAskTable }: SchemaModalProps) => {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([])
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [roleLabel, setRoleLabel] = useState<string | null>(null)

  const nodeTypes = useMemo(() => ({ tableNode: SchemaTableNode }), [])

  useEffect(() => {
    if (!isOpen) return

    setLoading(true)
    setError(null)
    setSearchQuery('')

    analysisService
      .getSchema(authOpts)
      .then((res) => {
        const dialect = res?.dialect
        setRoleLabel(res?.role || null)
        const rawTables = res?.tables || {}
        const rowCounts = res?.row_counts || {}
        const tableKinds = res?.table_kinds || {}
        const rawEdges: SchemaRelationship[] = Array.isArray(res?.relationships)
          ? res.relationships
          : []

        const schemaData: Record<string, SchemaColumn[]> = {}
        Object.entries(rawTables).forEach(([tbl, val]) => {
          if (Array.isArray(val)) schemaData[tbl] = val
        })

        const tableNames = Object.keys(schemaData)
        if (tableNames.length === 0) {
          setError('No tables or views are accessible for your active role.')
          return
        }

        const initialNodes: Node[] = tableNames.map((tableName) => ({
          id: tableName,
          type: 'tableNode',
          position: { x: 0, y: 0 },
          data: {
            label: tableName,
            dialect,
            kind: tableKinds[tableName] || 'table',
            rowCount: rowCounts[tableName],
            columns: schemaData[tableName] || [],
            onAskTable: onAskTable
              ? (tbl: string) => {
                  onClose()
                  onAskTable(tbl)
                }
              : undefined,
          },
        }))

        const generatedEdges: Edge[] = []
        rawEdges.forEach((rel) => {
          if (schemaData[rel.source] && schemaData[rel.target]) {
            const label =
              rel.source_col && rel.target_col
                ? `${rel.source_col} → ${rel.target_col}`
                : rel.source_col || undefined
            generatedEdges.push({
              id: rel.id || `edge-${rel.source}-${rel.target}-${rel.source_col || 'fk'}`,
              source: rel.source,
              target: rel.target,
              label,
              type: 'smoothstep',
              animated: true,
              style: { stroke: '#38bdf8', strokeWidth: 2 },
              labelStyle: { fill: '#cbd5e1', fontSize: 10 },
              labelBgStyle: { fill: '#0f172a' },
              markerEnd: { type: MarkerType.ArrowClosed, color: '#38bdf8' },
            })
          }
        })

        setNodes(layoutWithDagre(initialNodes, generatedEdges))
        setEdges(generatedEdges)
      })
      .catch((err) => {
        console.error('Failed to load schema graph:', err)
        setError('Failed to load the database schema graph.')
      })
      .finally(() => setLoading(false))
  }, [isOpen, authOpts.demoRole, authOpts.userEmail]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleSearchChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const q = e.target.value
      const lower = q.toLowerCase()
      setSearchQuery(q)

      setNodes((nds) =>
        nds.map((node) => {
          const tableName = node.id.toLowerCase()
          const nodeData = node.data as { columns?: SchemaColumn[] }
          const hasColMatch = nodeData.columns?.some((c) => c.name.toLowerCase().includes(lower))
          const isMatch = !lower || tableName.includes(lower) || Boolean(hasColMatch)

          return {
            ...node,
            style: { ...node.style, opacity: isMatch ? 1 : 0.2, transition: 'opacity 0.2s ease' },
          }
        }),
      )
    },
    [setNodes],
  )

  if (!isOpen) return null

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div className={styles.modalContent} onClick={(e) => e.stopPropagation()}>
        <div className={styles.header}>
          <div className={styles.titleGroup}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" strokeWidth="2">
              <ellipse cx="12" cy="5" rx="9" ry="3" />
              <path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" />
              <path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
            </svg>
            <h3>Database Schema Visualizer</h3>
            <span className={styles.subHint}>
              {roleLabel ? `Scoped to ${roleLabel.replace('_', ' ')} · ` : ''}Dagre Auto-Layout · Drag & Zoom
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <input
              type="text"
              placeholder="Search table or column..."
              value={searchQuery}
              onChange={handleSearchChange}
              style={{
                background: '#070b14',
                border: '1px solid #1e293b',
                color: '#e2e8f0',
                padding: '4px 10px',
                borderRadius: '6px',
                fontSize: '12px',
                outline: 'none',
                width: '180px',
              }}
            />
            <button type="button" className={styles.closeBtn} onClick={onClose} aria-label="Close schema modal">
              ✕
            </button>
          </div>
        </div>

        <div className={styles.canvasArea}>
          {loading && <div className={styles.loading}>Computing Dagre ER layout...</div>}
          {error && <div className={styles.errorMessage}>{error}</div>}

          {!loading && !error && (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              nodeTypes={nodeTypes}
              fitView
              fitViewOptions={{ padding: 0.18 }}
            >
              <Background color="#1e293b" gap={24} size={1.2} />
              <Controls style={{ fill: '#e2e8f0', background: '#0f172a', border: '1px solid #1e293b' }} />
              <MiniMap
                nodeColor={() => '#0284c7'}
                maskColor="rgba(15, 23, 42, 0.75)"
                style={{ background: '#0b1120', border: '1px solid #1e293b' }}
              />
            </ReactFlow>
          )}
        </div>
      </div>
    </div>
  )
}
