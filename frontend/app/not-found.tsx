/**
 * Custom 404 page.
 *
 * Next.js renders this when no route matches, including when a
 * Server Component calls `notFound()`. Keep it static (no client
 * components, no Supabase calls) so it works even when the rest of
 * the app is failing.
 */
import Link from 'next/link'
import { HolographicCard } from '@/components/ui/HolographicCard'

export default function NotFound() {
  return (
    <main
      id="main-content"
      role="main"
      className="min-h-screen flex items-center justify-center p-4 bg-obsidian text-white"
    >
      <HolographicCard className="max-w-md w-full p-8 text-center">
        <div className="font-mono text-xs text-signal-green uppercase tracking-widest mb-3">
          [ 404 // NO SIGNAL ]
        </div>
        <h1 className="text-3xl font-unbounded mb-3">Lost in the network.</h1>
        <p className="text-white/70 text-sm mb-8 leading-relaxed">
          The page you&apos;re looking for doesn&apos;t exist — or never did.
          The dashboard is one click away.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Link
            href="/dashboard"
            className="px-6 py-3 bg-indigo-glow text-white rounded-lg font-mono text-sm uppercase tracking-wider transition-opacity hover:opacity-90"
          >
            Command center
          </Link>
          <Link
            href="/"
            className="px-6 py-3 border border-white/20 text-white rounded-lg font-mono text-sm uppercase tracking-wider transition-colors hover:border-white/40"
          >
            Home
          </Link>
        </div>
      </HolographicCard>
    </main>
  )
}
