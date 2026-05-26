'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { motion } from 'framer-motion'
import { HolographicCard } from '@/components/ui/HolographicCard'
import { GlassInput } from '@/components/ui/Inputs'
import { Button } from '@/components/ui/Button'
import { AmbientLight } from '@/components/ui/AmbientLight'
import { LensCursor } from '@/components/ui/LensCursor'
import { createSupabaseBrowserClient } from '@/lib/supabase/client'
import Link from 'next/link'

export default function SignupPage() {
  const router = useRouter()
  const supabase = createSupabaseBrowserClient()

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [info, setInfo] = useState('')
  const [loading, setLoading] = useState(false)
  const [googleLoading, setGoogleLoading] = useState(false)

  const handlePasswordSignup = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setInfo('')

    if (!email || !password) {
      setError('Email and passphrase are required')
      return
    }
    if (password !== confirmPassword) {
      setError('Passphrases do not match')
      return
    }
    if (password.length < 8) {
      setError('Passphrase must be at least 8 characters')
      return
    }

    setLoading(true)
    try {
      const { data, error: signUpError } = await supabase.auth.signUp({
        email,
        password,
        options: {
          // Stored on auth.users.user_metadata so the dashboard can
          // greet the user by name on their very first session.
          data: { full_name: name || '' },
          emailRedirectTo: `${window.location.origin}/auth/callback?next=/onboarding`,
        },
      })
      if (signUpError) throw signUpError

      // Supabase projects with email confirmation enabled return a
      // user without an active session. Tell the user to check email.
      if (data.session) {
        router.refresh()
        router.replace('/onboarding')
      } else {
        setInfo(
          'Check your email to confirm your account. You can close this tab once verified — you\'ll be signed in automatically.',
        )
      }
    } catch (err: unknown) {
      const msg =
        (err as { message?: string })?.message ||
        'Registration failed. Please try again.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  const handleGoogleSignup = async () => {
    setGoogleLoading(true)
    setError('')
    setInfo('')
    try {
      const { error: oauthError } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: `${window.location.origin}/auth/callback?next=/onboarding`,
        },
      })
      if (oauthError) throw oauthError
    } catch (err: unknown) {
      const msg = (err as { message?: string })?.message || 'Google sign-up failed.'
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
              <div className="font-mono text-xs text-teal-400 uppercase tracking-widest mb-3">
                [ IDENTITY INITIALIZATION ]
              </div>
              <h2 className="text-xl font-bold text-white font-mono tracking-wider">
                REQUEST ACCESS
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

            {/* Info (e.g. "check your email") */}
            {info && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                className="mb-6 p-3 border border-teal-400/30 bg-teal-400/10 rounded-lg text-teal-300 text-sm font-mono"
                role="status"
              >
                ✓ {info}
              </motion.div>
            )}

            {/* Google OAuth — primary path */}
            <Button
              type="button"
              variant="ghost"
              className="w-full mb-6 flex items-center justify-center gap-3"
              onClick={handleGoogleSignup}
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
              <span className="text-[10px] text-white/30 font-mono uppercase tracking-wider">or sign up with email</span>
              <div className="flex-1 h-px bg-white/10" />
            </div>

            {/* Form */}
            <form onSubmit={handlePasswordSignup} className="space-y-5">
              <div>
                <label htmlFor="signup-name" className="block text-xs text-white/50 font-mono mb-2 uppercase tracking-wider">
                  Agent Designation
                </label>
                <GlassInput
                  id="signup-name"
                  type="text"
                  placeholder="John Doe"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  autoComplete="name"
                />
              </div>

              <div>
                <label htmlFor="signup-email" className="block text-xs text-white/50 font-mono mb-2 uppercase tracking-wider">
                  Email Vector
                </label>
                <GlassInput
                  id="signup-email"
                  type="email"
                  placeholder="agent@domain.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                  required
                />
              </div>

              <div>
                <label htmlFor="signup-password" className="block text-xs text-white/50 font-mono mb-2 uppercase tracking-wider">
                  Passphrase
                </label>
                <GlassInput
                  id="signup-password"
                  type="password"
                  placeholder="Minimum 8 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="new-password"
                  required
                />
              </div>

              <div>
                <label htmlFor="signup-confirm" className="block text-xs text-white/50 font-mono mb-2 uppercase tracking-wider">
                  Confirm Passphrase
                </label>
                <GlassInput
                  id="signup-confirm"
                  type="password"
                  placeholder="Re-enter passphrase"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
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
                    INITIALIZING AGENT...
                  </span>
                ) : (
                  '[ INITIALIZE_AGENT ]'
                )}
              </Button>
            </form>

            {/* Footer */}
            <div className="mt-8 text-center">
              <p className="text-white/40 text-sm font-mono">
                Existing clearance?{' '}
                <Link href="/login" className="text-teal-400 hover:text-teal-300 transition-colors underline">
                  [ AUTHENTICATE ]
                </Link>
              </p>
            </div>
          </HolographicCard>

          {/* Version Tag */}
          <div className="text-center mt-6 font-mono text-[10px] text-white/20 uppercase tracking-widest">
            CareerOS v1.0.0 // Quantum Architect
          </div>
        </motion.div>

        {/* Background Ring */}
        <div className="absolute inset-0 z-0 flex items-center justify-center pointer-events-none opacity-20">
          <motion.div
            animate={{ rotate: -360 }}
            transition={{ duration: 150, repeat: Infinity, ease: 'linear' }}
            className="w-[700px] h-[700px] border border-teal-500/10 rounded-full border-dashed"
          />
        </div>
      </main>
    </>
  )
}
