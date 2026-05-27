'use client'

/**
 * Dashboard-segment error boundary.
 *
 * Catches errors thrown inside any /dashboard/* page (and its
 * descendants) without unmounting the dashboard chrome (status bar +
 * rail nav). The user keeps their context and can navigate to a
 * different section instead of being kicked to the root error page.
 */
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { HolographicCard } from '@/components/ui/HolographicCard'
import { Button } from '@/components/ui/Button'

interface DashboardErrorProps {
  error: Error & { digest?: string }
  reset: () => void
}

export default function DashboardError({ error, reset }: DashboardErrorProps) {
  const [reported, setReported] = useState(false)

  useEffect(() => {
    // eslint-disable-next-line no-console
    console.error('[CareerOS dashboard] error:', error)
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
          tags: { boundary: 'app/dashboard/error.tsx' },
          extra: { digest: error.digest },
        })
      }
    } catch {
      // Sentry not wired — silent no-op.
    }
    setReported(true)
  }

  return (
    <div className="h-full flex items-center justify-center p-6">
      <HolographicCard className="max-w-md w-full p-8">
        <div className="font-mono text-xs text-warning-amber uppercase tracking-widest mb-3">
          [ MODULE FAILURE ]
        </div>
        <h2 className="text-xl font-unbounded mb-3">This section crashed.</h2>
        <p className="text-white/70 text-sm leading-relaxed mb-2">
          The rest of the dashboard is still running. Try the action again, or
          jump back to the command center.
        </p>
        {error.digest && (
          <p className="text-white/50 text-xs font-mono mb-6">
            Error ID: <span className="text-white/80">{error.digest}</span>
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <Button variant="primary" onClick={() => reset()} magnetic={false}>
            Retry
          </Button>
          <Link href="/dashboard">
            <Button variant="ghost" magnetic={false}>
              Command center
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
    </div>
  )
}
