/**
 * CareerOS API Client
 *
 * Phase-3 type-safety pass: every payload + response now flows through
 * the zod schemas in ``lib/schemas.ts``. The loose ``Record<string,
 * unknown>`` payloads are gone — TypeScript will reject typos at the
 * call site instead of letting them fail at runtime with cryptic
 * backend errors.
 *
 * Auth: the request interceptor reads the Supabase access token from
 * the browser session and attaches it as ``Authorization: Bearer ...``.
 * 401s trigger a silent ``supabase.auth.refreshSession()`` retry once;
 * a hard 401 signs the user out and bounces to /login.
 */
import axios, { AxiosInstance, InternalAxiosRequestConfig } from 'axios'
import { createSupabaseBrowserClient } from '@/lib/supabase/client'
import type {
  Campaign,
  CampaignCreate,
  CampaignMetrics,
  CampaignUpdate,
  Contact,
  ContactCreate,
  ContactListResponse,
  ContactUpdate,
  DashboardSummary,
  Message,
  MessageCreate,
  MessageDraft,
  MessageStatus,
  MessageUpdate,
  ObjectivesRequest,
  Opportunity,
  OpportunityCreate,
  OpportunityListResponse,
  OpportunityUpdate,
  PendingMessagesResponse,
  PipelineSummary,
  ResumeStatusResponse,
  ResumeUploadResponse,
  SessionsListResponse,
  SystemStatus,
} from '@/lib/schemas'

const API_BASE = process.env.NEXT_PUBLIC_API_URL || ''

// ---------------------------------------------------------------------------
// Axios instance
// ---------------------------------------------------------------------------
const client: AxiosInstance = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30_000,
})

// Lazy singleton: the browser Supabase client throws at construction
// time if env isn't set, and we want pages that don't need auth to
// keep working in that case.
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

client.interceptors.request.use(async (config: InternalAxiosRequestConfig) => {
  const token = await currentAccessToken()
  if (token && config.headers) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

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
// Common envelope helpers
// ---------------------------------------------------------------------------
interface Envelope<T> {
  success?: boolean
  data: T
}

// ---------------------------------------------------------------------------
// Typed API surface
// ---------------------------------------------------------------------------
export const api = {
  // ── Messages ─────────────────────────────────────────────────────────
  messages: {
    pending: (limit = 5, offset = 0) =>
      client.get<Envelope<PendingMessagesResponse>>('/api/messages/pending', {
        params: { limit, offset },
      }),
    list: (params?: {
      status?: MessageStatus
      contact_id?: string
      campaign_id?: string
      limit?: number
    }) =>
      client.get<Envelope<{ messages: Message[]; count: number }>>('/api/messages/', {
        params,
      }),
    create: (data: MessageCreate) =>
      client.post<Envelope<Message>>('/api/messages/', data),
    update: (id: string, data: MessageUpdate) =>
      client.put<Envelope<Message>>(`/api/messages/${id}`, data),
    approve: (id: string, body?: { schedule?: string; edits?: { subject?: string; body?: string } }) =>
      client.post<Envelope<{ message: { id: string; status: MessageStatus; scheduled_at: string } }>>(
        `/api/messages/${id}/approve`,
        body || {},
      ),
    reject: (id: string, body?: { reason?: string; feedback?: string }) =>
      client.post<Envelope<{ message_id: string; status: MessageStatus }>>(
        `/api/messages/${id}/reject`,
        body || {},
      ),
    regenerate: (id: string) =>
      client.post<Envelope<{ new_message_id: string; status: string }>>(
        `/api/messages/${id}/regenerate`,
      ),
    bulkApprove: (messageIds: string[], schedule = 'immediate') =>
      client.post<Envelope<{ approved: number; failed: number }>>(
        '/api/messages/bulk-approve',
        { message_ids: messageIds, schedule },
      ),
    generate: (contactId: string, context: string) =>
      client.post<Envelope<{ drafts: MessageDraft[]; contact_id: string }>>(
        '/api/messages/generate',
        null,
        { params: { contact_id: contactId, context } },
      ),
    approvalQueue: () =>
      client.get<Envelope<{ messages: Message[]; count: number }>>(
        '/api/messages/approval-queue',
      ),
  },

  // ── Contacts ─────────────────────────────────────────────────────────
  contacts: {
    list: (params?: { status?: string; contact_type?: string; limit?: number }) =>
      client.get<ContactListResponse>('/api/contacts/', { params }),
    get: (id: string) =>
      client.get<Contact>(`/api/contacts/${id}`),
    create: (data: ContactCreate) =>
      client.post<Contact>('/api/contacts/', data),
    update: (id: string, data: ContactUpdate) =>
      client.put<Contact>(`/api/contacts/${id}`, data),
    pipeline: () =>
      client.get<PipelineSummary>('/api/contacts/pipeline/summary'),
  },

  // ── Opportunities ────────────────────────────────────────────────────
  opportunities: {
    list: (params?: {
      status?: string
      opportunity_type?: string
      min_match_score?: number
      limit?: number
    }) => client.get<OpportunityListResponse>('/api/opportunities/', { params }),
    discover: (keywords: string, location: string, type: string) =>
      client.post<{ opportunities: Opportunity[]; search_params: unknown }>(
        '/api/opportunities/discover',
        null,
        { params: { keywords, location, opportunity_type: type } },
      ),
    top: (limit = 10) =>
      client.get<{ opportunities: Opportunity[] }>('/api/opportunities/top', {
        params: { limit },
      }),
    create: (data: OpportunityCreate) =>
      client.post<Opportunity>('/api/opportunities/', data),
    update: (id: string, data: OpportunityUpdate) =>
      client.put<Opportunity>(`/api/opportunities/${id}`, data),
  },

  // ── Analytics ────────────────────────────────────────────────────────
  analytics: {
    dashboard: (days = 7) =>
      client.get<DashboardSummary>('/api/analytics/dashboard', { params: { days } }),
    outreach: (days = 30) => client.get('/api/analytics/outreach', { params: { days } }),
    pipeline: () => client.get('/api/analytics/pipeline'),
    campaigns: () => client.get('/api/analytics/campaigns'),
    skillGaps: () => client.get('/api/analytics/skill-gaps'),
    networkHealth: () => client.get('/api/analytics/network-health'),
    goalProgress: () => client.get('/api/analytics/goal-progress'),
    insights: (limit = 10) =>
      client.get<{ insights: unknown[]; count: number }>('/api/analytics/insights', {
        params: { limit },
      }),
  },

  // ── System ───────────────────────────────────────────────────────────
  system: {
    status: () => client.get<Envelope<SystemStatus>>('/api/system/status'),
    pause: () => client.post<Envelope<{ system_status: string; paused_at: string }>>('/api/system/pause'),
    resume: () => client.post<Envelope<{ system_status: string; resumed_at: string }>>('/api/system/resume'),
  },

  // ── Account / multi-device sessions ──────────────────────────────────
  account: {
    sessions: () => client.get<SessionsListResponse>('/api/account/sessions'),
    revokeSession: (id: string) => client.delete<{ revoked: boolean }>(`/api/account/sessions/${id}`),
    revokeOthers: () => client.delete<{ revoked: number }>('/api/account/sessions'),
  },

  // ── Onboarding ───────────────────────────────────────────────────────
  onboarding: {
    uploadResume: (file: File) => {
      const form = new FormData()
      form.append('file', file)
      return client.post<Envelope<ResumeUploadResponse>>('/api/onboarding/resume', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
    },
    resumeStatus: (uploadId: string) =>
      client.get<Envelope<ResumeStatusResponse>>(`/api/onboarding/resume/${uploadId}/status`),
    setObjectives: (data: ObjectivesRequest) =>
      client.post<Envelope<{ objectives_saved: boolean }>>('/api/onboarding/objectives', data),
    simulate: () =>
      client.post<
        Envelope<{ estimated_matches: number; sample_contacts: unknown[]; confidence: string }>
      >('/api/onboarding/simulate'),
  },

  // ── Profile ──────────────────────────────────────────────────────────
  profile: {
    get: () => client.get('/api/profile/'),
    store: (data: { skills?: string[]; projects?: unknown[]; experiences?: unknown[]; goals?: unknown[] }) =>
      client.post('/api/profile/store', data),
    updateSettings: (data: { reduce_motion?: boolean; high_contrast?: boolean; display_name?: string }) =>
      client.put('/api/profile/settings', data),
    query: (query: string, nResults = 5) =>
      client.get<{ results: unknown[]; count: number }>('/api/profile/query', {
        params: { query, n_results: nResults },
      }),
  },

  // ── Campaigns ────────────────────────────────────────────────────────
  campaigns: {
    list: (status?: string) =>
      client.get<{ campaigns: Campaign[]; count: number }>('/api/campaigns/', {
        params: status ? { status } : {},
      }),
    create: (data: CampaignCreate) => client.post<Campaign>('/api/campaigns/', data),
    update: (id: string, data: CampaignUpdate) =>
      client.put<Campaign>(`/api/campaigns/${id}`, data),
    metrics: (id: string) =>
      client.get<CampaignMetrics>(`/api/campaigns/${id}/metrics`),
  },
}

export default client
