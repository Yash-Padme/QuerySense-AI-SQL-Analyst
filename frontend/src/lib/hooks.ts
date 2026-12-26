'use client'

import { useState, useCallback, useEffect, useRef } from 'react'
import axios from 'axios'
import { v4 as uuidv4 } from 'uuid'
import { analysisService } from './analysisService'
import {
  Chat,
  ChatResponse,
  QueryRunResult,
  RoleId,
  UserChatSession,
  UserProfile,
} from './types'

type GetTokenFn = () => Promise<string | null>

function extractErrorMessage(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail
    if (typeof detail === 'string' && detail.trim()) {
      return detail
    }
    return err.message || fallback
  }
  return err instanceof Error ? err.message : fallback
}

export const useTheme = () => {
  const [theme, setTheme] = useState<'light' | 'dark'>('light')

  useEffect(() => {
    const saved = typeof window !== 'undefined' ? window.localStorage.getItem('qs-theme') : null
    const initial = saved === 'dark' ? 'dark' : 'light'
    setTheme(initial)
    document.documentElement.setAttribute('data-theme', initial)
  }, [])

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === 'light' ? 'dark' : 'light'
      document.documentElement.setAttribute('data-theme', next)
      window.localStorage.setItem('qs-theme', next)
      return next
    })
  }, [])

  return { theme, toggleTheme }
}

export const useUserProfile = (userEmail?: string, getToken?: GetTokenFn) => {
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [demoRole, setDemoRoleState] = useState<RoleId | null>(null)

  useEffect(() => {
    const stored = typeof window !== 'undefined' ? window.localStorage.getItem('qs-demo-role') : null
    if (stored) setDemoRoleState(stored as RoleId)
  }, [])

  const refreshProfile = useCallback(async () => {
    try {
      const token = getToken ? await getToken().catch(() => null) : null
      const data = await analysisService.getMe({
        userEmail,
        authToken: token,
        demoRole,
      })
      setProfile(data)
    } catch (err) {
      console.error('Failed to fetch user profile:', err)
    }
  }, [userEmail, getToken, demoRole])

  useEffect(() => {
    refreshProfile()
  }, [refreshProfile])

  const setDemoRole = useCallback((role: RoleId) => {
    setDemoRoleState(role)
    if (typeof window !== 'undefined') {
      window.localStorage.setItem('qs-demo-role', role)
    }
  }, [])

  return { profile, demoRole, setDemoRole, refreshProfile }
}

export const useAnalystChat = (
  userEmail?: string,
  getToken?: GetTokenFn,
  demoRole?: string | null,
) => {
  const [chats, setChats] = useState<Chat[]>([])
  const [pendingMessage, setPendingMessage] = useState<string | null>(null)
  const [streamStep, setStreamStep] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [sessionId, setSessionId] = useState(() => uuidv4())
  const [userSessions, setUserSessions] = useState<UserChatSession[]>([])
  const [historySearch, setHistorySearch] = useState('')
  const prevEmailRef = useRef<string | undefined>(userEmail)
  const abortRef = useRef<AbortController | null>(null)

  const getSafeToken = useCallback(async (): Promise<string | null> => {
    if (!getToken) return null
    try {
      return await getToken()
    } catch {
      return null
    }
  }, [getToken])

  const refreshUserHistory = useCallback(
    async (query?: string) => {
      if (!userEmail) {
        setUserSessions([])
        return
      }
      try {
        const token = await getSafeToken()
        const history = await analysisService.getUserHistory(
          userEmail,
          { userEmail, authToken: token, demoRole },
          query ?? historySearch,
        )
        setUserSessions(history)
      } catch (err) {
        console.error('Failed to load user history:', err)
      }
    },
    [userEmail, getSafeToken, demoRole, historySearch],
  )

  useEffect(() => {
    if (prevEmailRef.current !== userEmail) {
      prevEmailRef.current = userEmail
      setChats([])
      setPendingMessage(null)
      setStreamStep(null)
      setError(null)
      setSessionId(uuidv4())
    }
    refreshUserHistory()
  }, [userEmail, refreshUserHistory])

  const stopGeneration = useCallback(() => {
    abortRef.current?.abort()
    abortRef.current = null
    setPendingMessage(null)
    setStreamStep(null)
    setLoading(false)
  }, [])

  const sendMessage = useCallback(
    async (message: string, currentEmail?: string) => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller

      setLoading(true)
      setError(null)
      setPendingMessage(message)
      setStreamStep('Connecting to AI SQL Analyst...')
      const emailToUse = currentEmail || userEmail || 'guest'

      try {
        const token = await getSafeToken()
        let finalData: ChatResponse | null = null
        let streamError: string | null = null

        await analysisService.streamChat(
          message,
          sessionId,
          { userEmail: emailToUse, authToken: token, demoRole },
          {
            onStep: (step) => setStreamStep(step),
            onResult: (data) => {
              finalData = data
            },
            onError: (detail) => {
              streamError = detail
            },
          },
          controller.signal,
        )

        if (streamError) {
          throw new Error(streamError)
        }

        if (finalData) {
          const data = finalData as ChatResponse
          const newChat: Chat = {
            id: uuidv4(),
            messageId: data.message_id || null,
            message,
            response: data.response,
            timestamp: new Date(),
            sql: data.sql,
            columns: data.columns,
            rows: data.rows,
            rowCount: data.row_count,
            executionMs: data.execution_ms,
            chartSpec: data.chart_spec,
            followUps: data.follow_ups,
            role: data.role,
          }
          setChats((prev) => [...prev, newChat])
          if (emailToUse !== 'guest') {
            refreshUserHistory()
          }
          return data.response
        }
        return ''
      } catch (err) {
        if ((err as { name?: string })?.name === 'AbortError') {
          return ''
        }
        const errorMessage = extractErrorMessage(err, 'Failed to send message')
        setError(errorMessage)
        throw err
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null
        }
        setPendingMessage(null)
        setStreamStep(null)
        setLoading(false)
      }
    },
    [sessionId, userEmail, getSafeToken, demoRole, refreshUserHistory],
  )

  const updateChatResult = useCallback((chatId: string, result: QueryRunResult) => {
    setChats((prev) =>
      prev.map((c) =>
        c.id === chatId
          ? {
              ...c,
              sql: result.sql,
              columns: result.columns,
              rows: result.rows,
              rowCount: result.row_count,
              executionMs: result.execution_ms,
              chartSpec: result.chart_spec,
            }
          : c,
      ),
    )
  }, [])

  const selectSession = useCallback(
    (targetSessionId: string) => {
      const session = userSessions.find((s) => s.session_id === targetSessionId)
      if (!session) return

      setSessionId(targetSessionId)
      setPendingMessage(null)
      setStreamStep(null)
      setError(null)

      const pairedChats: Chat[] = []
      const msgs = session.messages

      for (let i = 0; i < msgs.length; i++) {
        const current = msgs[i]
        if (current.sender === 'user') {
          const next = msgs[i + 1]
          const assistantMsg = next?.sender === 'assistant' ? next : null
          const meta = assistantMsg?.metadata
          pairedChats.push({
            id: current.id,
            messageId: assistantMsg?.id || null,
            message: current.content,
            response: assistantMsg ? assistantMsg.content : '',
            timestamp: new Date(current.timestamp),
            sql: meta?.sql,
            columns: meta?.columns,
            rows: meta?.rows,
            rowCount: meta?.row_count,
            executionMs: meta?.execution_ms,
            chartSpec: meta?.chart_spec,
            followUps: meta?.follow_ups,
            role: meta?.role,
          })
          if (assistantMsg) i++
        } else {
          const meta = current.metadata
          pairedChats.push({
            id: current.id,
            messageId: current.id,
            message: '',
            response: current.content,
            timestamp: new Date(current.timestamp),
            sql: meta?.sql,
            columns: meta?.columns,
            rows: meta?.rows,
            rowCount: meta?.row_count,
            executionMs: meta?.execution_ms,
            chartSpec: meta?.chart_spec,
            followUps: meta?.follow_ups,
            role: meta?.role,
          })
        }
      }
      setChats(pairedChats)
    },
    [userSessions],
  )

  const clearChats = useCallback(() => {
    abortRef.current?.abort()
    setChats([])
    setPendingMessage(null)
    setStreamStep(null)
    setError(null)
    setSessionId(uuidv4())
  }, [])

  const renameSession = useCallback(
    async (targetSessionId: string, newTitle: string) => {
      if (!userEmail || !newTitle.trim()) return
      try {
        const token = await getSafeToken()
        await analysisService.renameSession(targetSessionId, newTitle.trim(), {
          userEmail,
          authToken: token,
          demoRole,
        })
        setUserSessions((prev) =>
          prev.map((s) =>
            s.session_id === targetSessionId ? { ...s, title: newTitle.trim() } : s,
          ),
        )
      } catch (err) {
        setError(extractErrorMessage(err, 'Failed to rename session'))
      }
    },
    [userEmail, getSafeToken, demoRole],
  )

  const deleteSession = useCallback(
    async (targetSessionId: string) => {
      if (!userEmail) return
      try {
        const token = await getSafeToken()
        await analysisService.deleteUserSession(targetSessionId, userEmail, {
          userEmail,
          authToken: token,
          demoRole,
        })
        setUserSessions((prev) => prev.filter((s) => s.session_id !== targetSessionId))
        if (sessionId === targetSessionId) {
          clearChats()
        }
      } catch (err) {
        setError(extractErrorMessage(err, 'Failed to delete session'))
      }
    },
    [userEmail, sessionId, getSafeToken, demoRole, clearChats],
  )

  return {
    chats,
    pendingMessage,
    streamStep,
    loading,
    error,
    sessionId,
    userSessions,
    historySearch,
    setHistorySearch,
    sendMessage,
    stopGeneration,
    updateChatResult,
    selectSession,
    clearChats,
    refreshUserHistory,
    renameSession,
    deleteSession,
  }
}

export const useBackendHealth = () => {
  const [isOnline, setIsOnline] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const checkHealth = async () => {
      try {
        setLoading(true)
        const online = await analysisService.checkHealth()
        setIsOnline(online)
      } catch {
        setIsOnline(false)
      } finally {
        setLoading(false)
      }
    }
    checkHealth()
  }, [])

  return { isOnline, loading }
}
