/**
 * CareerOS API Client
 *
 * Axios instance wired to the FastAPI backend with:
 * - Auth token injection via request interceptor (reads from Supabase
 *   session — no more localStorage tokens)
 * - 401 → silent Supabase refresh → retry once; on hard 401 sign the
 *   user out and bounce to /login
 * - Fully typed API methods matching every backend route
 *
 * Migration note: the previous version stored access + refresh tokens
 * in `localStorage` and called the legacy `/auth/refresh` endpoint
 * directly. That path is gone — Supabase JS manages the refresh
 * lifecycle itself; we just read the current access token each request.
 */
import axios, { AxiosInstance, InternalAxiosRequestConfig } from 'axios'
import { createSupabaseBrowserClient } from '@/lib/supabase/client'

const API_BASE = process.env.NEXT_PUBLIC_API_URL || ''

// ---------------------------------------------------------------------------
// Axios instance
// ---------------------------------------------------------------------------
const client: AxiosInstance = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30_000,
})

// Lazy singleton: we only need one browser Supabase client per page.
// Creating it at module top-level would throw during SSR build for any
// page that imports `api` from a server context. Defer to first use.
let _supabase: ReturnType<typeof createSupabaseBrowserClient> | null = null
function getSupabase() {
  if (typeof window === 'undefined') return null
  if (!_supabase) _supabase = createSupabaseBrowserClient()
  return _supabase
}

async function currentAccessToken(): Promise<string | null> {
  const supabase = getSupabase()
  if (!supabase) return null
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

// --- Request interceptor: attach Supabase bearer token ---
client.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
  const token = await currentAccessToken()
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// --- Response interceptor: handle 401 by asking Supabase to refresh ---
client.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config
    if (error.response?.status === 401 && !original?._retry) {
      original._retry = true

      const supabase = getSupabase()
      if (!supabase) return Promise.reject(error)

      const { data, error: refreshErr } = await supabase.auth.refreshSession()
      if (refreshErr || !data.session) {
        // Hard sign-out — likely expired refresh token, account
        // deleted, or session revoked from another device.
        await supabase.auth.signOut()
        if (typeof window !== 'undefined' && !window.location.pathname.startsWith('/login')) {
          window.location.href = '/login'
        }
        return Promise.reject(error)
      }

      original.headers = original.headers || {}
      original.headers.Authorization = `Bearer ${data.session.access_token}`
      return client(original)
    }
    return Promise.reject(error)
  },
)

// ---------------------------------------------------------------------------
// Typed API Surface
//
// NOTE: payload `data` parameters are still loosely typed
// (`Record<string, unknown>`). Phase 3 replaces these with zod schemas
// in `lib/schemas.ts` for end-to-end type safety. Phase 1 keeps the
// surface stable so the auth migration is the only moving part.
// ---------------------------------------------------------------------------

export const api = {
  // ── Messages ─────────────────────────────────────────────────────────
  messages: {
    pending: (limit = 5, offset = 0) =>
      client.get('/api/messages/pending', { params: { limit, offset } }),
    list: (params?: { status?: string; contact_id?: string; campaign_id?: string; limit?: number }) =>
      client.get('/api/messages/', { params }),
    create: (data: Record<string, unknown>) =>
      client.post('/api/messages/', data),
    update: (id: string, data: Record<string, unknown>) =>
      client.put(`/api/messages/${id}`, data),
    approve: (id: string, body?: { schedule?: string; edits?: Record<string, string> }) =>
      client.post(`/api/messages/${id}/approve`, body || {}),
    reject: (id: string, body?: { reason?: string; feedback?: string }) =>
      client.post(`/api/messages/${id}/reject`, body || {}),
    regenerate: (id: string) =>
      client.post(`/api/messages/${id}/regenerate`),
    bulkApprove: (messageIds: string[], schedule = 'immediate') =>
      client.post('/api/messages/bulk-approve', { message_ids: messageIds, schedule }),
    generate: (contactId: string, context: string) =>
      client.post('/api/messages/generate', null, { params: { contact_id: contactId, context } }),
    approvalQueue: () =>
      client.get('/api/messages/approval-queue'),
  },

  // ── Contacts ─────────────────────────────────────────────────────────
  contacts: {
    list: (params?: { status?: string; contact_type?: string; limit?: number }) =>
      client.get('/api/contacts/', { params }),
    get: (id: string) =>
      client.get(`/api/contacts/${id}`),
    create: (data: Record<string, unknown>) =>
      client.post('/api/contacts/', data),
    update: (id: string, data: Record<string, unknown>) =>
      client.put(`/api/contacts/${id}`, data),
    pipeline: () =>
      client.get('/api/contacts/pipeline/summary'),
  },

  // ── Opportunities ────────────────────────────────────────────────────
  opportunities: {
    list: (params?: { status?: string; opportunity_type?: string; min_match_score?: number; limit?: number }) =>
      client.get('/api/opportunities/', { params }),
    discover: (keywords: string, location: string, type: string) =>
      client.post('/api/opportunities/discover', null, { params: { keywords, location, opportunity_type: type } }),
    top: (limit = 10) =>
      client.get('/api/opportunities/top', { params: { limit } }),
    create: (data: Record<string, unknown>) =>
      client.post('/api/opportunities/', data),
    update: (id: string, data: Record<string, unknown>) =>
      client.put(`/api/opportunities/${id}`, data),
  },

  // ── Analytics ────────────────────────────────────────────────────────
  analytics: {
    dashboard: (days = 7) =>
      client.get('/api/analytics/dashboard', { params: { days } }),
    outreach: (days = 30) =>
      client.get('/api/analytics/outreach', { params: { days } }),
    pipeline: () =>
      client.get('/api/analytics/pipeline'),
    campaigns: () =>
      client.get('/api/analytics/campaigns'),
    skillGaps: () =>
      client.get('/api/analytics/skill-gaps'),
    networkHealth: () =>
      client.get('/api/analytics/network-health'),
    goalProgress: () =>
      client.get('/api/analytics/goal-progress'),
    insights: (limit = 10) =>
      client.get('/api/analytics/insights', { params: { limit } }),
  },

  // ── System ───────────────────────────────────────────────────────────
  system: {
    status: () =>
      client.get('/api/system/status'),
    pause: () =>
      client.post('/api/system/pause'),
    resume: () =>
      client.post('/api/system/resume'),
  },

  // ── Onboarding ───────────────────────────────────────────────────────
  onboarding: {
    uploadResume: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return client.post('/api/onboarding/resume', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    },
    resumeStatus: (uploadId: string) =>
      client.get(`/api/onboarding/resume/${uploadId}/status`),
    setObjectives: (data: {
      target_roles: string[]
      target_companies: string[]
      locations: string[]
      exclusions?: { companies?: string[]; keywords?: string[] }
    }) => client.post('/api/onboarding/objectives', data),
    simulate: () =>
      client.post('/api/onboarding/simulate'),
  },

  // ── Profile ──────────────────────────────────────────────────────────
  profile: {
    get: () =>
      client.get('/api/profile/'),
    store: (data: Record<string, unknown>) =>
      client.post('/api/profile/store', data),
    updateSettings: (data: Record<string, unknown>) =>
      client.put('/api/profile/settings', data),
    query: (query: string, nResults = 5) =>
      client.get('/api/profile/query', { params: { query, n_results: nResults } }),
  },

  // ── Campaigns ────────────────────────────────────────────────────────
  campaigns: {
    list: (status?: string) =>
      client.get('/api/campaigns/', { params: status ? { status } : {} }),
    create: (data: Record<string, unknown>) =>
      client.post('/api/campaigns/', data),
    update: (id: string, data: Record<string, unknown>) =>
      client.put(`/api/campaigns/${id}`, data),
    metrics: (id: string) =>
      client.get(`/api/campaigns/${id}/metrics`),
  },
}

export default client
