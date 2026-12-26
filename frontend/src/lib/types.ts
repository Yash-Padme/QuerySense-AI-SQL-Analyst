export type RoleId =
  | 'business_analyst'
  | 'product_manager'
  | 'sales_manager'
  | 'hr_manager'
  | 'admin'

export interface RolePolicy {
  id: RoleId
  label: string
  description: string
  pg_role: string
  allowed_tables: string[]
  suggested_prompts: string[]
}

export interface UserProfile {
  email: string
  role: RoleId
  role_label: string
  role_description: string
  pg_role: string
  allowed_tables: string[]
  suggested_prompts: string[]
  demo_mode: boolean
  available_roles: RolePolicy[]
}

export interface ChartSpec {
  title: string
  type: 'bar' | 'line' | 'area' | 'pie' | 'scatter'
  xKey: string
  yKey: string
  availableTypes?: Array<'bar' | 'line' | 'area' | 'pie' | 'scatter'>
  data: Array<Record<string, string | number | null>>
}

export interface ChatRequest {
  message: string
  session_id: string
  user_email?: string
}

export interface ChatResponse {
  response: string
  message_id?: string | null
  sql?: string | null
  columns?: string[]
  rows?: Array<Record<string, unknown>>
  row_count?: number
  execution_ms?: number
  chart_spec?: ChartSpec | null
  follow_ups?: string[]
  role?: RoleId
}

export interface QueryRunResult {
  sql: string
  columns: string[]
  rows: Array<Record<string, unknown>>
  row_count: number
  execution_ms: number
  chart_spec: ChartSpec | null
}

export interface SchemaColumn {
  name: string
  type: string
  is_pk?: boolean
  nullable?: boolean
}

export interface SchemaRelationship {
  id: string
  source: string
  target: string
  source_col?: string | null
  target_col?: string | null
}

export interface DatabaseSchema {
  dialect?: string
  role?: string | null
  tables: Record<string, SchemaColumn[]>
  row_counts?: Record<string, number>
  table_kinds?: Record<string, 'table' | 'view'>
  relationships: SchemaRelationship[]
}

export interface Chat {
  id: string
  messageId?: string | null
  message: string
  response: string
  timestamp: Date
  sql?: string | null
  columns?: string[]
  rows?: Array<Record<string, unknown>>
  rowCount?: number
  executionMs?: number
  chartSpec?: ChartSpec | null
  followUps?: string[]
  role?: string
}

export interface ChatHistoryMessage {
  id: string
  sender: 'user' | 'assistant'
  content: string
  timestamp: string
  metadata?: {
    sql?: string | null
    columns?: string[]
    rows?: Array<Record<string, unknown>>
    row_count?: number
    execution_ms?: number
    chart_spec?: ChartSpec | null
    follow_ups?: string[]
    role?: string
  } | null
}

export interface UserChatSession {
  session_id: string
  title: string
  created_at: string
  updated_at: string
  messages: ChatHistoryMessage[]
}

export interface DynamicKPI {
  label: string
  value: string
}

export interface DynamicChartDataPoint {
  label: string
  value: number
}

export interface DynamicChart {
  title: string
  type: 'bar' | 'area' | 'line' | 'pie'
  data: DynamicChartDataPoint[]
}

export interface DynamicInsightsResponse {
  role?: string
  role_label?: string
  summary: string
  kpis: DynamicKPI[]
  charts: DynamicChart[]
}

export interface PinnedChart {
  id: number
  user_email: string
  role: string
  title: string
  chart_type: 'bar' | 'line' | 'area' | 'pie' | 'scatter'
  x_key: string
  y_key: string
  data: Array<Record<string, string | number | null>>
  sql_query?: string | null
  created_at: string
}

export interface GlossaryTerm {
  id: number
  term: string
  sql_definition: string
  description: string
  example_question?: string | null
  example_sql?: string | null
  created_by: string
  created_at: string
}

export interface AuditLogEntry {
  id: number
  user_email: string
  role: string
  question?: string | null
  sql_query: string
  status: string
  row_count: number
  execution_ms: number
  error_message?: string | null
  created_at: string
}

export interface UserRoleAssignment {
  user_email: string
  role: RoleId
  updated_at: string
}

export interface SharedReport {
  share_id: string
  title: string
  question: string
  answer: string
  sql_query?: string | null
  columns: string[]
  rows: Array<Record<string, unknown>>
  chart?: ChartSpec | null
  created_at: string
}

export interface UploadedDataset {
  table_name: string
  columns: string[]
  row_count: number
  preview: Array<Record<string, unknown>>
  database: string
}
