/**
 * CareerOS Custom Hooks.
 *
 * Auth-related hooks were rewritten to read from the Supabase-backed
 * AuthProvider context instead of the deleted Zustand store.
 * `useProtectedRoute` is now a thin compatibility shim — the real
 * protection happens in the edge middleware (`frontend/middleware.ts`)
 * which redirects unauthenticated users server-side before any page
 * renders.
 */
'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { api } from './api'
import { useAuth } from '@/components/AuthProvider'
import { AxiosResponse } from 'axios'

// ---------------------------------------------------------------------------
// useApiCall — generic hook for any API call with loading/error state
// ---------------------------------------------------------------------------
export function useApiCall<T = unknown>(
  fetcher: () => Promise<AxiosResponse<T>>,
  deps: unknown[] = [],
  autoFetch = true,
) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(autoFetch)
  const [error, setError] = useState<string | null>(null)

  const execute = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetcher()
      setData(res.data)
      return res.data
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Request failed'
      setError(message)
      return null
    } finally {
      setLoading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  useEffect(() => {
    if (autoFetch) execute()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoFetch, ...deps])

  return { data, loading, error, refetch: execute }
}

// ---------------------------------------------------------------------------
// useProtectedRoute — compatibility shim
// ---------------------------------------------------------------------------
/**
 * Client-side guard. NOT the primary protection — the middleware does
 * that server-side. This hook exists so existing page code that calls
 * `useProtectedRoute()` keeps working during the migration and gets a
 * second-chance redirect if the middleware ever lets a request through
 * (e.g. during a brief Supabase outage).
 */
export function useProtectedRoute() {
  const router = useRouter()
  const { user, loading } = useAuth()

  useEffect(() => {
    if (!loading && !user) {
      router.replace('/login')
    }
  }, [user, loading, router])

  return { isAuthenticated: !!user, isLoading: loading }
}

// ---------------------------------------------------------------------------
// useSystemStatus — polls GET /api/system/status every interval
// ---------------------------------------------------------------------------
export interface SystemStatus {
  status: string
  pending_messages: number
  messages_sent_today: number
  daily_limit: number
  health: {
    database: string
    queue: string
    ai_service: string
  }
}

export function useSystemStatus(intervalMs = 30_000) {
  const [status, setStatus] = useState<SystemStatus | null>(null)
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const { user } = useAuth()
  const isAuthenticated = !!user

  const fetch = useCallback(async () => {
    if (!isAuthenticated) return
    try {
      const { data } = await api.system.status()
      setStatus(data.data)
    } catch {
      // Silently fail — status bar degrades gracefully
    }
  }, [isAuthenticated])

  useEffect(() => {
    fetch()
    timerRef.current = setInterval(fetch, intervalMs)
    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
    }
  }, [fetch, intervalMs])

  return status
}
