/**
 * Server-side Supabase client (Server Components, Route Handlers,
 * Server Actions).
 *
 * Uses Next.js's `cookies()` from `next/headers` so the session is
 * read from the request and any refresh writes go back into the
 * response. Works in both RSC reads and Server Action writes.
 *
 * Note: Server Components run in a read-only request context for
 * cookies. The `set`/`remove` calls below are wrapped in try/catch
 * because they will throw in RSC reads — that's expected and harmless;
 * the middleware does the actual cookie writing for session refresh.
 */
import { createServerClient, type CookieOptions } from '@supabase/ssr'
import { cookies } from 'next/headers'

export function createSupabaseServerClient() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY

  if (!url || !anonKey) {
    throw new Error(
      'Supabase env not configured. Set NEXT_PUBLIC_SUPABASE_URL and ' +
        'NEXT_PUBLIC_SUPABASE_ANON_KEY in your environment.',
    )
  }

  const cookieStore = cookies()

  return createServerClient(url, anonKey, {
    cookies: {
      get(name: string) {
        return cookieStore.get(name)?.value
      },
      set(name: string, value: string, options: CookieOptions) {
        try {
          cookieStore.set({ name, value, ...options })
        } catch {
          // Called from a Server Component read context; ignore.
          // The middleware refreshes cookies on every request.
        }
      },
      remove(name: string, options: CookieOptions) {
        try {
          cookieStore.set({ name, value: '', ...options })
        } catch {
          // Same as above.
        }
      },
    },
  })
}

/**
 * Resolve the currently authenticated user from a Server Component or
 * Route Handler. Returns ``null`` when no session is present.
 *
 * Prefer this over inlining ``createSupabaseServerClient().auth.getUser()``
 * everywhere; the wrapper keeps the call surface consistent.
 */
export async function getServerUser() {
  const supabase = createSupabaseServerClient()
  const {
    data: { user },
  } = await supabase.auth.getUser()
  return user
}
