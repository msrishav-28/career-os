'use client'

import { Suspense, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { motion } from 'framer-motion'
import { HolographicCard } from '@/components/ui/HolographicCard'
import { GlassInput } from '@/components/ui/Inputs'
import { Button } from '@/components/ui/Button'
import { AmbientLight } from '@/components/ui/AmbientLight'
import { LensCursor } from '@/components/ui/LensCursor'
import { createSupabaseBrowserClient } from '@/lib/supabase/client'
import Link from 'next/link'

// Next.js requires components that call `useSearchParams()` to sit
// under a Suspense boundary so the page can statically prerender
// outside the dynamic section. We export the outer component as the
// default and read search params inside the suspended child.
export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  )
}

function LoginInner() {
  const router = useRouter()
  const searchParams = useSearchParams()
  // After OAuth or successful sign-in, bounce back to the originally
  // requested path. The middleware appends ?next=... on redirect.
  const next = searchParams.get('next') || '/dashboard'

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)

  const supabase = createSupabaseBrowserClient()

  const handlePasswordLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!email || !password) {
      setError('All fields are required')
      return
    }
    setLoading(true)
    setError('')
    try {
      const { error: signInError } = await supabase.auth.signInWithPassword({
        email,
        password,
      })
      if (signInError) throw signInError
      // Trigger a hard navigation so the middleware re-evaluates and
      // Server Components see the freshly set cookie.
      router.refresh()
      router.replace(next)
    } catch (err: unknown) {
      const msg =
        (err as { message?: string })?.message ||
        'Authentication failed. Check your credentials.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleGoogleLogin = async () => {
    setGoogleLoading(true)
    setError('')
    try {
      const { error: oauthError } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: `${window.location.origin}/auth/callback?next=${encodeURIComponent(next)}`,
        },
      })
      if (oauthError) throw oauthError
      // signInWithOAuth navigates away; if we get here, nothing happened.
    } catch (err: unknown) {
      const msg = (err as { message?: string })?.message || 'Google sign-in failed.'
      setError(msg)
      setGoogleLoading(false)
    }
  }

  return (
    <>
      <AmbientLight />
      <LensCursor />

      <main
        id="main-content"
        role="main"
        className="relative min-h-screen flex flex-col items-center justify-center p-4 overflow-hidden z-10"
      >
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
          className="w-full max-w-md z-20"
        >
          {/* Logo */}
          <div className="text-center mb-10">
            <h1 className="text-4xl sm:text-5xl font-unbounded text-white tracking-tight">
              CareerOS
            </h1>
          </div>

          <HolographicCard className="p-8">
            {/* Header */}
            <div className="text-center mb-8">
              <div className="font-mono text-xs text-signal-green uppercase tracking-widest mb-3">
                [ SECURE CONNECTION ESTABLISHED ]
              </div>
              <h2 className="text-xl font-bold text-white font-mono tracking-wider">
                SYSTEM ACCESS
              </h2>
            </div>

            {/* Error */}
            {error && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                className="mb-6 p-3 border border-alert-red/30 bg-alert-red/10 rounded-lg text-alert-red text-sm font-mono"
                role="alert"
              >
                ⚠ {error}
              </motion.div>
            )}

            {/* Google OAuth — primary path */}
            <Button
              type="button"
              variant="ghost"
              className="w-full mb-6 flex items-center justify-center gap-3"
              onClick={handleGoogleLogin}
              disabled={googleLoading || loading}
              magnetic={false}
            >
              {googleLoading ? (
                <span className="flex items-center gap-2">
                  <motion.span
                    animate={{ rotate: 360 }}
                    transition={{ repeat: Infinity, duration: 1, ease: 'linear' }}
                    className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full"
                  />
                  REDIRECTING...
                </span>
              ) : (
                <>
                  {/* Google "G" mark */}
                  <svg className="w-5 h-5" viewBox="0 0 24 24" aria-hidden="true">
                    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A10.99 10.99 0 0012 23z"/>
                    <path fill="#FBBC05" d="M5.84 14.1c-.22-.66-.35-1.36-.35-2.1 0-.73.13-1.44.35-2.1V7.06H2.18A10.99 10.99 0 001 12c0 1.77.42 3.44 1.18 4.94l3.66-2.84z"/>
                    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84C6.71 7.31 9.14 5.38 12 5.38z"/>
                  </svg>
                  Continue with Google
                </>
              )}
            </Button>

            {/* Divider */}
            <div className="flex items-center gap-3 mb-6">
              <div className="flex-1 h-px bg-white/10" />
              <span className="text-[10px] text-white/30 font-mono uppercase tracking-wider">or</span>
              <div className="flex-1 h-px bg-white/10" />
            </div>

            {/* Email/password fallback */}
            <form onSubmit={handlePasswordLogin} className="space-y-5">
              <div>
                <label htmlFor="login-email" className="block text-xs text-white/50 font-mono mb-2 uppercase tracking-wider">
                  Email Vector
                </label>
                <GlassInput
                  id="login-email"
                  type="email"
                  placeholder="agent@domain.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                  required
                />
              </div>

              <div>
                <label htmlFor="login-password" className="block text-xs text-white/50 font-mono mb-2 uppercase tracking-wider">
                  Passphrase
                </label>
                <GlassInput
                  id="login-password"
                  type="password"
                  placeholder="••••••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </div>

              <Button
                type="submit"
                variant="primary"
                className="w-full mt-2"
                disabled={loading || googleLoading}
                magnetic={false}
              >
                {loading ? (
                  <span className="flex items-center gap-2">
                    <motion.span
                      animate={{ rotate: 360 }}
                      transition={{ repeat: Infinity, duration: 1, ease: 'linear' }}
                      className="inline-block w-4 h-4 border-2 border-white/30 border-t-white rounded-full"
                    />
                    AUTHENTICATING...
                  </span>
                ) : (
                  '[ AUTHENTICATE ]'
                )}
              </Button>
            </form>

            {/* Footer */}
            <div className="mt-8 text-center">
              <p className="text-white/40 text-sm font-mono">
                No clearance?{' '}
                <Link href="/signup" className="text-teal-400 hover:text-teal-300 transition-colors underline">
                  [ REQUEST_ACCESS ]
                </Link>
              </p>
            </div>
          </HolographicCard>

          {/* Version Tag */}
          <div className="text-center mt-6 font-mono text-[10px] text-white/20 uppercase tracking-widest">
            CareerOS v1.0.0 // Quantum Architect
          </div>
        </motion.div>

        {/* Background Rings */}
        <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none opacity-20">
          <motion.div
            animate={{ rotate: 360 }}
            transition={{ duration: 120, repeat: Infinity, ease: 'linear' }}
            className="w-[600px] h-[600px] border border-indigo-500/10 rounded-full"
          />
        </div>
      </main>
    </>
  )
}
