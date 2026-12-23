# Production Dockerfile for Frontend
FROM node:22-alpine AS base

# Install dependencies only when needed
FROM base AS deps
RUN apk add --no-cache libc6-compat
WORKDIR /app

# Copy package files
COPY package.json package-lock.json ./
RUN npm ci

# Rebuild the source code only when needed
FROM base AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# shared/ at the repo root (plain TypeScript the site and Studio both use; tsconfig @shared/* = ../shared/*): passed as the build
# context 'shared' (docker-compose additional_contexts, images.yml build-contexts)
COPY --from=shared . /shared

# Public site settings are baked into the client bundle at BUILD time (Next.js NEXT_PUBLIC_*).
ARG NEXT_PUBLIC_BUSINESS_NAME="Avasetu"
ARG NEXT_PUBLIC_CONTACT_EMAIL=
ARG NEXT_PUBLIC_WHATSAPP_NUMBER=
ARG NEXT_PUBLIC_CONTACT_WHATSAPP=
# the project pages' Call button rings this number; empty, no Call button shows
ARG NEXT_PUBLIC_PROJECT_CALL_NUMBER=
ARG NEXT_PUBLIC_SITE_URL=
ARG NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION=
ARG NEXT_PUBLIC_BING_SITE_VERIFICATION=
# the browser key for Google's Map / Satellite embeds (restricted to avasetu.in and the Maps Embed API); without it the switch hides
ARG NEXT_PUBLIC_MAPS_EMBED_KEY=
ENV NEXT_PUBLIC_BUSINESS_NAME=$NEXT_PUBLIC_BUSINESS_NAME \
    NEXT_PUBLIC_CONTACT_EMAIL=$NEXT_PUBLIC_CONTACT_EMAIL \
    NEXT_PUBLIC_CONTACT_WHATSAPP=$NEXT_PUBLIC_CONTACT_WHATSAPP \
    NEXT_PUBLIC_WHATSAPP_NUMBER=$NEXT_PUBLIC_WHATSAPP_NUMBER \
    NEXT_PUBLIC_PROJECT_CALL_NUMBER=$NEXT_PUBLIC_PROJECT_CALL_NUMBER \
    NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
    NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION=$NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION \
    NEXT_PUBLIC_BING_SITE_VERIFICATION=$NEXT_PUBLIC_BING_SITE_VERIFICATION \
    NEXT_PUBLIC_MAPS_EMBED_KEY=$NEXT_PUBLIC_MAPS_EMBED_KEY

# Build the application
RUN npm run build

# Production image, copy all the files and run next
FROM base AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

# Create non-root user
RUN addgroup --system --gid 1001 nodejs
RUN adduser --system --uid 1001 nextjs

# Copy built application
COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

COPY --from=builder --chown=nextjs:nodejs /app/start.js ./start.js

# where the kept pages' copies go (KEPT_PAGES_DIR, docker-compose.yml): a new volume takes this folder's owner
RUN mkdir -p /kept && chown nextjs:nodejs /kept

# Switch to non-root user
USER nextjs

# Expose port
EXPOSE 3000

ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

# Run the application
CMD ["node", "start.js"]