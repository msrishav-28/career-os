/**
 * Browser-side Supabase client.
 *
 * Use this in Client Components (`'use client'`) for direct
 * auth/data calls from the browser. Cookies are read/written via the
 * `@supabase/ssr` shared cookie store so sessions stay in sync with
 * Server Components and the middleware.
 *
 * Do NOT import this from Server Components — use
 * `lib/supabase/server.ts` there.
 */
import { createBrowserClient } from '@supabase/ssr'

export function createSupabaseBrowserClient() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY

  if (!url || !anonKey) {
    // Fail loudly in development. Without these env vars the app is
    // un-authenticatable — better to surface this immediately than
    // ship a broken login page.
    throw new Error(
      'Supabase env not configured. Set NEXT_PUBLIC_SUPABASE_URL and ' +
        'NEXT_PUBLIC_SUPABASE_ANON_KEY in your environment (.env.local for dev, ' +
        'Vercel project settings for prod).',
    )
  }

  return createBrowserClient(url, anonKey)
}
