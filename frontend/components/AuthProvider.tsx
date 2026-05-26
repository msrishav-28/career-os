'use client'

/**
 * AuthProvider — exposes the current Supabase user to client components
 * via React context, and keeps it fresh via `onAuthStateChange`.
 *
 * Previously this hydrated a Zustand store from localStorage; tokens
 * now live in Supabase-managed httpOnly cookies and the source of
 * truth is `supabase.auth.getUser()`. The Server Component layout
 * (`app/dashboard/layout.tsx`) gates protected pages BEFORE this
 * provider mounts, so the client side is only responsible for
 * keeping the rendered user info in sync.
 */
import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import type { User } from '@supabase/supabase-js'
import { createSupabaseBrowserClient } from '@/lib/supabase/client'

interface AuthContextValue {
  user: User | null
  loading: boolean
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  loading: true,
  signOut: async () => {},
})

export function AuthProvider({
  children,
  initialUser = null,
}: {
  children: React.ReactNode
  // Server Components can pre-seed the user so we avoid a hydration
  // flash where `user` is briefly null even for signed-in visitors.
  initialUser?: User | null
}) {
  const supabase = useMemo(() => {
    if (typeof window === 'undefined') return null
    try {
      return createSupabaseBrowserClient()
    } catch {
      // Env vars not set yet — fall back to anonymous state. The
      // middleware will redirect protected routes anyway.
      return null
    }
  }, [])

  const [user, setUser] = useState<User | null>(initialUser)
  const [loading, setLoading] = useState(initialUser === null)

  useEffect(() => {
    if (!supabase) {
      setLoading(false)
      return
    }

    // Initial fetch (in case server-side seed was stale).
    let active = true
    supabase.auth.getUser().then(({ data }) => {
      if (!active) return
      setUser(data.user)
      setLoading(false)
    })

    const { data: sub } = supabase.auth.onAuthStateChange((_event, session) => {
      setUser(session?.user ?? null)
    })

    return () => {
      active = false
      sub.subscription.unsubscribe()
    }
  }, [supabase])

  const signOut = async () => {
    if (!supabase) return
    await supabase.auth.signOut()
    if (typeof window !== 'undefined') {
      window.location.href = '/login'
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, signOut }}>{children}</AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
