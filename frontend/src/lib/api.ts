import axios from 'axios'

function normalizeApiUrl(rawUrl?: string): string {
  const base = (rawUrl || 'http://localhost:8000').trim().replace(/\/+$/, '')
  return base.endsWith('/api/v1') ? base : `${base}/api/v1`
}

export const API_URL = normalizeApiUrl(process.env.NEXT_PUBLIC_API_URL)

const apiClient = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
})

export function buildRequestHeaders(
  token?: string | null,
  demoRole?: string | null,
): Record<string, string> {
  const headers: Record<string, string> = {}
  if (token) headers.Authorization = `Bearer ${token}`
  if (demoRole) headers['X-Demo-Role'] = demoRole
  return headers
}

export default apiClient
