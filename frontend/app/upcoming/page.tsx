import React from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import MarketingShell from '@/components/marketing/MarketingShell'
import { getMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { getUpcomingBriefs } from '@/lib/site/hubs'
import { placePath } from '@/lib/site/paths'
import { UPCOMING_PATH, upcomingByArea } from '@/lib/site/upcoming'

// Every project MahaRERA has not registered, in one place, by area (lib/site/upcoming). Information only, and out of search like
// each project's own page (areastats/upcoming.py).

export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)

export function generateMetadata(): Metadata {
  const meta = pageMetadata(getMarketingConfig(), {
    title: 'Upcoming Pune projects, not yet MahaRERA registered',
    description: 'Projects announced in Pune that MahaRERA has not registered yet, listed by area. Information only: no prices, bookings or enquiries.',
    path: UPCOMING_PATH,
  })
  return { ...meta, robots: { index: false, follow: true } }
}

export default async function UpcomingProjectsPage() {
  const areas = upcomingByArea(await getUpcomingBriefs())
  return (
    <MarketingShell infoOnly>
      <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:py-10" style={AVASETU_SITE_VARS}>
        <nav aria-label="Breadcrumb" className="text-sm text-slate-600">
          <Link href="/" className="underline underline-offset-2">Home</Link> / <Link href="/projects" className="underline underline-offset-2">Projects</Link>
        </nav>
        <header>
          <h1 className="text-3xl font-bold text-slate-900">Upcoming projects, not yet MahaRERA registered</h1>
          <p className="mt-3 max-w-3xl text-slate-800">
            These have been announced, but MahaRERA has not registered them, so no one may sell or take a booking for them. We take
            no enquiries for them. Do not pay anyone for one until it has a MahaRERA number.
          </p>
        </header>
        <nav aria-label="Areas">
          <ul className="flex list-none flex-wrap gap-2 p-0">
            {areas.map((a) => (
              <li key={a.slug}>
                <a href={`#${a.slug}`} className="inline-flex min-h-[44px] items-center rounded-full border border-slate-300 bg-white px-4 font-semibold text-slate-800 no-underline">
                  {a.name} ({a.items.length})
                </a>
              </li>
            ))}
          </ul>
        </nav>
        {areas.map((a) => (
          <section key={a.slug} id={a.slug} aria-labelledby={`${a.slug}-title`} className="scroll-mt-20" data-testid="upcoming-area">
            <h2 id={`${a.slug}-title`} className="text-xl font-semibold text-slate-900">{a.name} ({a.items.length})</h2>
            <ul className="mt-3 grid list-none gap-3 p-0 sm:grid-cols-3">
              {a.items.map((u) => (
                <li key={u.path}>
                  <Link href={u.path} className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-4 text-[#0f2340] no-underline hover:border-[#0f2340]">
                    <span className="flex h-10 items-center">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      {u.logo ? <img src={u.logo} alt={`${u.builder} logo`} loading="lazy" decoding="async" className="max-h-10 w-auto max-w-[150px] object-contain" />
                        : <span className="font-bold">{u.builder}</span>}
                    </span>
                    <span className="mt-2 font-semibold">{u.name}</span>
                    {u.note && <span className="text-sm text-slate-700">{u.note}</span>}
                    <span className="mt-2 text-xs font-medium text-amber-800">Not yet registered with MahaRERA</span>
                  </Link>
                </li>
              ))}
            </ul>
            <p className="mt-3 text-sm">
              <Link href={placePath(a.slug)} className="font-medium text-[#0f2340] underline underline-offset-4">Registered projects in {a.name}</Link>
            </p>
          </section>
        ))}
      </div>
    </MarketingShell>
  )
}
