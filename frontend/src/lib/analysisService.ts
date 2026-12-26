import apiClient, { API_URL, buildRequestHeaders } from './api'
import {
  AuditLogEntry,
  ChartSpec,
  ChatRequest,
  ChatResponse,
  DatabaseSchema,
  DynamicInsightsResponse,
  GlossaryTerm,
  PinnedChart,
  QueryRunResult,
  SharedReport,
  UploadedDataset,
  UserChatSession,
  UserProfile,
  UserRoleAssignment,
} from './types'

export interface AuthOpts {
  userEmail?: string
  authToken?: string | null
  demoRole?: string | null
}

export const analysisService = {
  async getMe(opts: AuthOpts = {}): Promise<UserProfile> {
    const res = await apiClient.get<UserProfile>('/analyst/me', {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return res.data
  },

  async chat(
    message: string,
    sessionId: string,
    opts: AuthOpts = {},
  ): Promise<ChatResponse> {
    const payload: ChatRequest = {
      message,
      session_id: sessionId,
      user_email: opts.userEmail || 'guest',
    }
    const response = await apiClient.post<ChatResponse>('/analyst/chat', payload, {
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return response.data
  },

  /**
   * Stream chat progress steps and final structured result via SSE.
   */
  async streamChat(
    message: string,
    sessionId: string,
    opts: AuthOpts,
    callbacks: {
      onStep: (step: string) => void
      onResult: (data: ChatResponse) => void
      onError: (detail: string) => void
    },
    signal?: AbortSignal,
  ): Promise<void> {
    const response = await fetch(`${API_URL}/analyst/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...buildRequestHeaders(opts.authToken, opts.demoRole),
      },
      body: JSON.stringify({
        message,
        session_id: sessionId,
        user_email: opts.userEmail || 'guest',
      }),
      signal,
    })

    if (!response.ok || !response.body) {
      let detail = `Request failed (${response.status})`
      try {
        const errJson = await response.json()
        if (errJson?.detail) detail = String(errJson.detail)
      } catch {
        // ignore parse errors
      }
      throw new Error(detail)
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    const processChunk = (rawEvent: string) => {
      const lines = rawEvent.split('\n')
      let eventName = 'message'
      let dataLine = ''
      for (const line of lines) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          dataLine += line.slice(5).trim()
        }
      }
      if (!dataLine) return
      const parsed = JSON.parse(dataLine)
      if (eventName === 'step' && parsed.step) {
        callbacks.onStep(String(parsed.step))
      } else if (eventName === 'result') {
        callbacks.onResult(parsed as ChatResponse)
      } else if (eventName === 'error') {
        callbacks.onError(String(parsed.detail || 'Agent execution failed.'))
      }
    }

    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const parts = buffer.split('\n\n')
      buffer = parts.pop() || ''
      for (const part of parts) {
        if (part.trim()) processChunk(part)
      }
    }
    if (buffer.trim()) {
      processChunk(buffer)
    }
  },

  async runSql(sql: string, question: string | undefined, opts: AuthOpts = {}): Promise<QueryRunResult> {
    const res = await apiClient.post<QueryRunResult>(
      '/analyst/query/run',
      { sql, question },
      {
        params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
        headers: buildRequestHeaders(opts.authToken, opts.demoRole),
      },
    )
    return res.data
  },

  async getUserHistory(
    userEmail: string,
    opts: AuthOpts = {},
    search?: string,
  ): Promise<UserChatSession[]> {
    try {
      const response = await apiClient.get<UserChatSession[]>('/analyst/history', {
        params: { user_email: userEmail, ...(search ? { q: search } : {}) },
        headers: buildRequestHeaders(opts.authToken, opts.demoRole),
      })
      return response.data
    } catch (error) {
      console.error('Error fetching user chat history:', error)
      return []
    }
  },

  async renameSession(sessionId: string, title: string, opts: AuthOpts = {}): Promise<void> {
    await apiClient.patch(
      `/analyst/history/${sessionId}`,
      { title },
      {
        params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
        headers: buildRequestHeaders(opts.authToken, opts.demoRole),
      },
    )
  },

  async deleteUserSession(sessionId: string, userEmail: string, opts: AuthOpts = {}): Promise<void> {
    await apiClient.delete(`/analyst/history/${sessionId}`, {
      params: { user_email: userEmail },
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
  },

  async getSchema(opts: AuthOpts = {}): Promise<DatabaseSchema> {
    const response = await apiClient.get<DatabaseSchema>('/analyst/schema', {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return response.data
  },

  async getInsights(refresh = false, opts: AuthOpts = {}): Promise<DynamicInsightsResponse> {
    const response = await apiClient.get<DynamicInsightsResponse>('/analyst/insights', {
      params: {
        ...(refresh ? { refresh: true } : {}),
        ...(opts.userEmail ? { user_email: opts.userEmail } : {}),
      },
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return response.data
  },

  async submitFeedback(
    rating: 1 | -1,
    sessionId: string | undefined,
    messageId: string | undefined,
    opts: AuthOpts = {},
  ): Promise<void> {
    await apiClient.post(
      '/analyst/feedback',
      { rating, session_id: sessionId, message_id: messageId },
      {
        params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
        headers: buildRequestHeaders(opts.authToken, opts.demoRole),
      },
    )
  },

  async getGlossary(): Promise<GlossaryTerm[]> {
    const res = await apiClient.get<GlossaryTerm[]>('/analyst/glossary')
    return res.data
  },

  async saveGlossaryTerm(
    payload: {
      term: string
      sql_definition: string
      description: string
      example_question?: string
      example_sql?: string
    },
    opts: AuthOpts = {},
  ): Promise<GlossaryTerm> {
    const res = await apiClient.post<GlossaryTerm>('/analyst/glossary', payload, {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return res.data
  },

  async deleteGlossaryTerm(id: number): Promise<void> {
    await apiClient.delete(`/analyst/glossary/${id}`)
  },

  async getPins(opts: AuthOpts = {}): Promise<PinnedChart[]> {
    const res = await apiClient.get<PinnedChart[]>('/analyst/pins', {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return res.data
  },

  async pinChart(chart: ChartSpec, sqlQuery: string | null | undefined, opts: AuthOpts = {}): Promise<PinnedChart> {
    const res = await apiClient.post<PinnedChart>(
      '/analyst/pins',
      {
        title: chart.title,
        chart_type: chart.type,
        x_key: chart.xKey,
        y_key: chart.yKey,
        data: chart.data,
        sql_query: sqlQuery || null,
      },
      {
        params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
        headers: buildRequestHeaders(opts.authToken, opts.demoRole),
      },
    )
    return res.data
  },

  async deletePin(id: number, opts: AuthOpts = {}): Promise<void> {
    await apiClient.delete(`/analyst/pins/${id}`, {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
  },

  async createShare(
    payload: {
      title: string
      question: string
      answer: string
      sql_query?: string | null
      columns?: string[]
      rows?: Array<Record<string, unknown>>
      chart?: ChartSpec | null
    },
    opts: AuthOpts = {},
  ): Promise<{ share_id: string; created_at: string }> {
    const res = await apiClient.post('/analyst/share', payload, {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return res.data
  },

  async getShare(shareId: string): Promise<SharedReport> {
    const res = await apiClient.get<SharedReport>(`/analyst/share/${shareId}`)
    return res.data
  },

  async getAdminRoles(opts: AuthOpts = {}): Promise<UserRoleAssignment[]> {
    const res = await apiClient.get<UserRoleAssignment[]>('/analyst/admin/roles', {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return res.data
  },

  async assignUserRole(targetEmail: string, role: string, opts: AuthOpts = {}): Promise<void> {
    await apiClient.put(
      '/analyst/admin/roles',
      { user_email: targetEmail, role },
      {
        params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
        headers: buildRequestHeaders(opts.authToken, opts.demoRole),
      },
    )
  },

  async getAuditLogs(opts: AuthOpts = {}, roleFilter?: string): Promise<AuditLogEntry[]> {
    const res = await apiClient.get<AuditLogEntry[]>('/analyst/audit-logs', {
      params: {
        limit: 100,
        ...(roleFilter ? { role: roleFilter } : {}),
        ...(opts.userEmail ? { user_email: opts.userEmail } : {}),
      },
      headers: buildRequestHeaders(opts.authToken, opts.demoRole),
    })
    return res.data
  },

  async uploadCsv(file: File, opts: AuthOpts = {}): Promise<UploadedDataset> {
    const formData = new FormData()
    formData.append('file', file)
    const res = await apiClient.post<UploadedDataset>('/analyst/dataset/upload', formData, {
      params: opts.userEmail ? { user_email: opts.userEmail } : undefined,
      headers: {
        ...buildRequestHeaders(opts.authToken, opts.demoRole),
        'Content-Type': 'multipart/form-data',
      },
    })
    return res.data
  },

  async checkHealth(): Promise<boolean> {
    try {
      const response = await apiClient.get('/analyst/health')
      return response.status === 200
    } catch {
      return false
    }
  },
}
