'use client'

/**
 * SWR data layer.
 *
 * One hook per list endpoint. Each hook:
 *   - returns ``{ data, error, isLoading, mutate }`` (SWR's normal shape)
 *   - hits the typed API client in ``lib/api.ts``
 *   - shares a stable cache key across the app so different
 *     components see the same data without independent fetches
 *
 * Mutation helpers (``addContactOptimistic``, ``approveMessageOptimistic``,
 * ...) take an SWRConfiguration's ``mutate`` and apply an optimistic
 * update on top of the cached list. If the server call rejects, SWR
 * automatically rolls back the cache to its prior value.
 *
 * The previous pattern was: page mounts -> useEffect fetch -> setState
 * -> create/update -> manual refetch. Lots of code, no cache sharing,
 * no optimistic UX. This module replaces all of that.
 */
import useSWR, { SWRConfiguration, useSWRConfig } from 'swr'
import { api } from '@/lib/api'
import type {
  Campaign,
  Contact,
  ContactCreate,
  DashboardSummary,
  MessageDraft,
  Opportunity,
  PipelineSummary,
  SystemStatus,
} from '@/lib/schemas'


// ---------------------------------------------------------------------------
// Cache keys — stable strings so different hook calls share the same
// SWR cache entry. Functions for keys-with-args so callers can pass
// the same value to ``mutate`` later for revalidation.
// ---------------------------------------------------------------------------
export const swrKeys = {
  contacts: (params?: { limit?: number; status?: string }) =>
    ['contacts', params?.limit ?? 200, params?.status ?? 'all'] as const,
  pipelineSummary: () => ['pipeline-summary'] as const,
  messagesPending: (limit = 5, offset = 0) =>
    ['messages-pending', limit, offset] as const,
  opportunities: (params?: { limit?: number; min_match_score?: number }) =>
    ['opportunities', params?.limit ?? 50, params?.min_match_score ?? null] as const,
  campaigns: () => ['campaigns'] as const,
  dashboardSummary: (days = 7) => ['dashboard-summary', days] as const,
  systemStatus: () => ['system-status'] as const,
}


// ---------------------------------------------------------------------------
// Hooks
// ---------------------------------------------------------------------------
export function useContacts(params?: { limit?: number; status?: string }, options?: SWRConfiguration) {
  return useSWR(
    swrKeys.contacts(params),
    async () => {
      const { data } = await api.contacts.list(params)
      return data?.contacts ?? []
    },
    options,
  )
}

export function usePipelineSummary(options?: SWRConfiguration) {
  return useSWR<PipelineSummary>(
    swrKeys.pipelineSummary(),
    async () => {
      const { data } = await api.contacts.pipeline()
      return data ?? {}
    },
    options,
  )
}

export function usePendingMessages(limit = 5, offset = 0, options?: SWRConfiguration) {
  return useSWR(
    swrKeys.messagesPending(limit, offset),
    async () => {
      const { data } = await api.messages.pending(limit, offset)
      return data?.data ?? { drafts: [] as MessageDraft[], total: 0, has_more: false }
    },
    options,
  )
}

export function useOpportunities(
  params?: { limit?: number; min_match_score?: number; opportunity_type?: string; status?: string },
  options?: SWRConfiguration,
) {
  return useSWR<Opportunity[]>(
    swrKeys.opportunities(params),
    async () => {
      const { data } = await api.opportunities.list(params)
      return data?.opportunities ?? []
    },
    options,
  )
}

export function useCampaigns(options?: SWRConfiguration) {
  return useSWR<Campaign[]>(
    swrKeys.campaigns(),
    async () => {
      const { data } = await api.campaigns.list()
      return data?.campaigns ?? []
    },
    options,
  )
}

export function useDashboardSummary(days = 7, options?: SWRConfiguration) {
  return useSWR<DashboardSummary | null>(
    swrKeys.dashboardSummary(days),
    async () => {
      const { data } = await api.analytics.dashboard(days)
      return data ?? null
    },
    options,
  )
}

/**
 * System status, polled every ``intervalMs`` (default 30s). Replaces
 * the manual setInterval in lib/hooks.ts::useSystemStatus.
 */
export function useSystemStatus(intervalMs = 30_000) {
  return useSWR<SystemStatus | null>(
    swrKeys.systemStatus(),
    async () => {
      const { data } = await api.system.status()
      return data?.data ?? null
    },
    {
      refreshInterval: intervalMs,
      revalidateOnFocus: true,
      keepPreviousData: true,
    },
  )
}


// ---------------------------------------------------------------------------
// Optimistic mutation helpers
//
// Pattern: call these from a click handler. They wrap SWR's mutate()
// with the right cache-keys, optimistic data, and rollback shape.
// ---------------------------------------------------------------------------
export function useContactMutations() {
  const { mutate } = useSWRConfig()

  const createOptimistic = async (input: ContactCreate) => {
    const optimistic: Contact = {
      id: `optimistic-${Math.random().toString(36).slice(2)}`,
      ...input,
    }
    await mutate(
      swrKeys.contacts(),
      async (current: Contact[] = []) => {
        // Show the new contact immediately. The real one replaces it
        // when the server responds.
        try {
          const { data } = await api.contacts.create(input)
          return [data, ...current.filter((c) => c.id !== optimistic.id)]
        } catch (err) {
          // Surface the error so the caller's toast handler fires.
          // SWR will roll the cache back to the pre-optimistic state.
          throw err
        }
      },
      {
        optimisticData: (current: Contact[] = []) => [optimistic, ...current],
        rollbackOnError: true,
        populateCache: true,
        revalidate: false,
      },
    )
    // Also re-fetch the pipeline summary since the new contact changes counts.
    mutate(swrKeys.pipelineSummary())
  }

  return { createOptimistic }
}

export function useMessageMutations() {
  const { mutate } = useSWRConfig()

  const approveOptimistic = async (id: string) => {
    await mutate(
      swrKeys.messagesPending(),
      async (current?: { drafts: MessageDraft[]; total: number; has_more: boolean }) => {
        await api.messages.approve(id)
        const remaining = (current?.drafts ?? []).filter((d) => d.id !== id)
        return {
          drafts: remaining,
          total: Math.max(0, (current?.total ?? remaining.length) - 1),
          has_more: current?.has_more ?? false,
        }
      },
      {
        optimisticData: (current?: { drafts: MessageDraft[]; total: number; has_more: boolean }) => ({
          drafts: (current?.drafts ?? []).filter((d) => d.id !== id),
          total: Math.max(0, (current?.total ?? 1) - 1),
          has_more: current?.has_more ?? false,
        }),
        rollbackOnError: true,
        populateCache: true,
        revalidate: false,
      },
    )
  }

  const rejectOptimistic = async (id: string, reason?: string) => {
    await mutate(
      swrKeys.messagesPending(),
      async (current?: { drafts: MessageDraft[]; total: number; has_more: boolean }) => {
        await api.messages.reject(id, { reason })
        const remaining = (current?.drafts ?? []).filter((d) => d.id !== id)
        return {
          drafts: remaining,
          total: Math.max(0, (current?.total ?? remaining.length) - 1),
          has_more: current?.has_more ?? false,
        }
      },
      {
        optimisticData: (current?: { drafts: MessageDraft[]; total: number; has_more: boolean }) => ({
          drafts: (current?.drafts ?? []).filter((d) => d.id !== id),
          total: Math.max(0, (current?.total ?? 1) - 1),
          has_more: current?.has_more ?? false,
        }),
        rollbackOnError: true,
        populateCache: true,
        revalidate: false,
      },
    )
  }

  return { approveOptimistic, rejectOptimistic }
}
