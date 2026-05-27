# syntax=docker/dockerfile:1.7
#
# Multi-stage build for the CareerOS Next.js 14 frontend.
#
#   Stage 1 (deps)    — install node_modules once, with the lockfile
#                       as the cache key.
#   Stage 2 (builder) — run `next build`. Produces the standalone
#                       server bundle in .next/standalone.
#   Stage 3 (runner)  — minimal Alpine image that runs `node server.js`.
#                       No dev dependencies, no source, no source maps.
#
# Image size on disk: ~150MB.

# ---------- Stage 1: deps ----------
FROM node:20-alpine AS deps
WORKDIR /app

# Better libc compat with native deps (Sharp, etc.) on Alpine.
RUN apk add --no-cache libc6-compat

COPY package.json package-lock.json* ./
# `npm ci` requires a lockfile and won't drift. If the lockfile is
# absent (rare), fall back to `npm install`.
RUN \
  if [ -f package-lock.json ]; then npm ci; \
  else npm install; \
  fi

# ---------- Stage 2: builder ----------
FROM node:20-alpine AS builder
WORKDIR /app

COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Next.js bakes any NEXT_PUBLIC_* env vars into the client bundle at
# build time. Pass them in as build-args from docker-compose / fly.
ARG NEXT_PUBLIC_API_URL
ARG NEXT_PUBLIC_SUPABASE_URL
ARG NEXT_PUBLIC_SUPABASE_ANON_KEY
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_SUPABASE_URL=$NEXT_PUBLIC_SUPABASE_URL
ENV NEXT_PUBLIC_SUPABASE_ANON_KEY=$NEXT_PUBLIC_SUPABASE_ANON_KEY

# Disable Next.js telemetry on every build.
ENV NEXT_TELEMETRY_DISABLED=1

RUN npm run build

# ---------- Stage 3: runner ----------
FROM node:20-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

# Run as an unprivileged user.
RUN addgroup --system --gid 1001 nodejs \
 && adduser --system --uid 1001 nextjs

# The standalone output bundles only what's needed to run the server.
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static
COPY --from=builder --chown=nextjs:nodejs /app/public ./public

USER nextjs

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget --no-verbose --tries=1 --spider http://127.0.0.1:3000/ || exit 1

CMD ["node", "server.js"]
