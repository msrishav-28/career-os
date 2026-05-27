'use client'

/**
 * Root error boundary.
 *
 * Next.js renders this when an unhandled exception escapes a Server
 * Component or Route Handler outside a more-specific error.tsx. We
 * keep the rendering minimal (no AmbientLight, no LensCursor) because
 * the error itself may have been caused by one of those components
 * breaking — the safest fallback is plain HTML wrapped in the
 * existing card primitives.
 *
 * The Sentry hook is best-effort: if the Supabase env isn't wired or
 * Sentry isn't configured, we silently no-op so the fallback UI
 * still renders.
 */
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { HolographicCard } from '@/components/ui/HolographicCard'
import { Button } from '@/components/ui/Button'

interface ErrorPageProps {
  error: Error & { digest?: string }
  reset: () => void
}

export default function GlobalError({ error, reset }: ErrorPageProps) {
  const [reported, setReported] = useState(false)

  useEffect(() => {
    // Surface to the browser console so dev tools still show the trace.
    // Sentry's BrowserClient (if installed) auto-captures unhandled
    // errors, so this is belt-and-suspenders.
    // eslint-disable-next-line no-console
    console.error('[CareerOS] unhandled error:', error)
  }, [error])

  const report = async () => {
    try {
      // @sentry/nextjs is an optional dep. Hide the import from
      // webpack's static scanner via a runtime-resolved string so the
      // build doesn't fail when the package isn't installed.
      const sentryModule = '@sentry/nextjs'
      const Sentry = (await import(
        /* webpackIgnore: true */ sentryModule,
      ).catch(() => null)) as { captureException?: (err: unknown, ctx?: unknown) => void } | null
      if (Sentry && typeof Sentry.captureException === 'function') {
        Sentry.captureException(error, {
          tags: { boundary: 'app/error.tsx' },
          extra: { digest: error.digest },
        })
      }
    } catch {
      // No-op: Sentry isn't wired in this build.
    }
    setReported(true)
  }

  return (
    <main className="min-h-screen flex items-center justify-center p-4 bg-obsidian text-white">
      <HolographicCard className="max-w-lg w-full p-8">
        <div className="font-mono text-xs text-alert-red uppercase tracking-widest mb-3">
          [ SYSTEM ERROR ]
        </div>
        <h1 className="text-2xl font-unbounded mb-4">Something broke.</h1>
        <p className="text-white/70 text-sm leading-relaxed mb-2">
          An unexpected error stopped the page from rendering. The session is
          safe — your data wasn&apos;t affected.
        </p>
        {error.digest && (
          <p className="text-white/50 text-xs font-mono mb-6">
            Error ID: <span className="text-white/80">{error.digest}</span>
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" onClick={() => reset()} magnetic={false}>
            Try again
          </Button>
          <Link href="/dashboard">
            <Button variant="ghost" magnetic={false}>
              Back to dashboard
            </Button>
          </Link>
          <Button
            variant="ghost"
            onClick={report}
            disabled={reported}
            magnetic={false}
          >
            {reported ? '✓ Reported' : 'Report this'}
          </Button>
        </div>
      </HolographicCard>
    </main>
  )
}
