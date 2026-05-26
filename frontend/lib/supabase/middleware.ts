/**
 * Edge-middleware Supabase helper.
 *
 * Called from `frontend/middleware.ts` on every request to:
 * 1. Read the Supabase session cookie from the incoming request.
 * 2. Touch ``supabase.auth.getUser()`` so a near-expiry token is
 *    silently refreshed and the new cookie is written onto the
 *    response.
 * 3. Return both the refreshed response and the resolved user so the
 *    outer middleware can decide whether to redirect.
 *
 * This is the recommended pattern from the Supabase Next.js docs
 * (https://supabase.com/docs/guides/auth/server-side/nextjs).
 */
import { createServerClient, type CookieOptions } from '@supabase/ssr'
import { NextResponse, type NextRequest } from 'next/server'

export async function updateSession(request: NextRequest) {
  let response = NextResponse.next({
    request: { headers: request.headers },
  })

  const url = process.env.NEXT_PUBLIC_SUPABASE_URL
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY
  if (!url || !anonKey) {
    // Supabase not configured — treat as anonymous request. Outer
    // middleware will fall back to redirecting protected paths.
    return { response, user: null }
  }

  const supabase = createServerClient(url, anonKey, {
    cookies: {
      get(name: string) {
        return request.cookies.get(name)?.value
      },
      set(name: string, value: string, options: CookieOptions) {
        request.cookies.set({ name, value, ...options })
        response = NextResponse.next({ request: { headers: request.headers } })
        response.cookies.set({ name, value, ...options })
      },
      remove(name: string, options: CookieOptions) {
        request.cookies.set({ name, value: '', ...options })
        response = NextResponse.next({ request: { headers: request.headers } })
        response.cookies.set({ name, value: '', ...options })
      },
    },
  })

  // Calling getUser() triggers an automatic refresh if the access
  // token is near expiry. The cookie hook above persists the new
  // tokens onto the response.
  const {
    data: { user },
  } = await supabase.auth.getUser()

  return { response, user }
}
