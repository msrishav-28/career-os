/**
 * Next.js edge middleware — real server-side route protection.
 *
 * What changed from the previous version:
 *   The old middleware read `careeros_token` from cookies — a cookie
 *   the app never set (tokens lived in localStorage). It was security
 *   theatre that always allowed requests through, relying on a
 *   client-side hook to redirect. That hook only ran after hydration,
 *   so unauthenticated users could briefly see protected page shells.
 *
 *   This version uses the Supabase SSR cookie session. Cookies are
 *   httpOnly + Secure (in prod), refreshed in-flight on every
 *   request, and the redirect happens on the edge *before* any
 *   protected page renders. Real protection.
 */
import { NextResponse, type NextRequest } from 'next/server'
import { updateSession } from '@/lib/supabase/middleware'

// Paths that don't require auth.
const PUBLIC_PATHS = new Set<string>(['/', '/login', '/signup', '/auth/callback'])

// Paths reachable while logged out only.
const LOGGED_OUT_ONLY = new Set<string>(['/login', '/signup'])

function isPublicPath(pathname: string): boolean {
  if (PUBLIC_PATHS.has(pathname)) return true
  // Auth callback subpaths (e.g. /auth/callback?code=...) are always
  // public — Supabase needs to land here to exchange the OAuth code.
  if (pathname.startsWith('/auth/')) return true
  return false
}

export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl

  // Static assets / framework internals — never run auth logic.
  if (
    pathname.startsWith('/_next') ||
    pathname.startsWith('/favicon') ||
    pathname.includes('.') // images, fonts, etc.
  ) {
    return NextResponse.next()
  }

  // Refresh Supabase session cookies (handles silent token refresh).
  const { response, user } = await updateSession(request)

  // Unauthenticated user trying to reach a protected path → /login.
  if (!user && !isPublicPath(pathname)) {
    const redirectUrl = request.nextUrl.clone()
    redirectUrl.pathname = '/login'
    redirectUrl.searchParams.set('next', pathname)
    return NextResponse.redirect(redirectUrl)
  }

  // Authenticated user landing on /login or /signup → /dashboard.
  // Prevents the bounce-back-and-flicker UX where a signed-in user
  // sees the auth page briefly before client-side code redirects.
  if (user && LOGGED_OUT_ONLY.has(pathname)) {
    const redirectUrl = request.nextUrl.clone()
    redirectUrl.pathname = '/dashboard'
    redirectUrl.search = ''
    return NextResponse.redirect(redirectUrl)
  }

  return response
}

export const config = {
  // Run middleware on everything except static assets. The function
  // itself does the protected-vs-public split.
  matcher: ['/((?!_next/static|_next/image|favicon.ico).*)'],
}
