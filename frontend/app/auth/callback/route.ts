/**
 * Supabase OAuth callback handler.
 *
 * Supabase redirects here after Google sign-in with a `?code=...`
 * query param. We exchange the code for a session (which sets the
 * httpOnly cookies via the SSR cookie hooks), then bounce the user
 * to the `next` path provided on the original sign-in call
 * (defaults to /dashboard).
 *
 * On error, we route back to /login with an error message.
 */
import { NextRequest, NextResponse } from 'next/server'
import { createSupabaseServerClient } from '@/lib/supabase/server'

export async function GET(request: NextRequest) {
  const { searchParams, origin } = request.nextUrl
  const code = searchParams.get('code')
  const next = searchParams.get('next') || '/dashboard'

  // Some providers return ?error=... instead of a code on failure.
  const oauthError = searchParams.get('error_description') || searchParams.get('error')
  if (oauthError) {
    const loginUrl = new URL('/login', origin)
    loginUrl.searchParams.set('error', oauthError)
    return NextResponse.redirect(loginUrl)
  }

  if (!code) {
    const loginUrl = new URL('/login', origin)
    loginUrl.searchParams.set('error', 'Missing OAuth code')
    return NextResponse.redirect(loginUrl)
  }

  const supabase = createSupabaseServerClient()
  const { error } = await supabase.auth.exchangeCodeForSession(code)
  if (error) {
    const loginUrl = new URL('/login', origin)
    loginUrl.searchParams.set('error', error.message)
    return NextResponse.redirect(loginUrl)
  }

  // Successful sign-in — go to the intended destination.
  return NextResponse.redirect(new URL(next, origin))
}
