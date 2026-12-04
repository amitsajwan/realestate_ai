import React from 'react'
import type { Metadata } from 'next'
import { clipWords } from '@/lib/site/format'
import { notFound } from 'next/navigation'
import MarketingShell from '@/components/marketing/MarketingShell'
import { NewsEmpty } from '@/components/news/NewsGrid'
import { TrackerPage } from '@/components/news/Trackers'
import TrackerReference from '@/components/news/TrackerReference'
import { getNearReference } from '@/lib/news/reference'
import { getMarketingConfig } from '@/lib/marketing/config'
import { articleJsonLd, breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { fetchTracker, TRACKER_TEXT, TRACKERS_PATH, trackerDate, trackerFaqJsonLd, trackerPath } from '@/lib/news/trackers'

export const revalidate = 60

/** Each page is made on its first visit and then kept, remade in the background at most once per `revalidate`. Without this
 *  (an empty list) a page with a [segment] is rendered on every visit and sent `no-store` (Next 16, generateStaticParams). */
export async function generateStaticParams() {
  return []
}


type Props = { params: Promise<{ slug: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params
  const res = await fetchTracker(slug)
  if (!res.ok) return {}
  const t = res.tracker
  // people search "<thing> status": the title says it with today's date, the description is the status itself
  return pageMetadata(getMarketingConfig(), {
    title: `${TRACKER_TEXT.h1(t.name)} (${trackerDate(t.as_of)})`,
    description: `${clipWords(t.status, 140)} (as of ${trackerDate(t.as_of)})`,
    path: trackerPath(t.slug),
  })
}

export default async function TrackerRoute({ params }: Props) {
  const { slug } = await params
  const res = await fetchTracker(slug)
  if (!res.ok && res.notFound) notFound()
  const cfg = getMarketingConfig()
  const faq = res.ok ? trackerFaqJsonLd(res.tracker) : null
  return (
    <MarketingShell>
      {res.ok ? (
        <>
          {/* dateModified is the last day the status was known to hold: a new report alone does not change it, a check does */}
          <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(articleJsonLd(cfg, {
            title: TRACKER_TEXT.h1(res.tracker.name), summary: res.tracker.status, path: trackerPath(res.tracker.slug), updated: res.tracker.as_of,
          })) }} />
          <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(breadcrumbJsonLd(cfg.siteUrl, [
            { name: 'Home', path: '/' }, { name: 'News', path: '/news' }, { name: TRACKER_TEXT.all, path: TRACKERS_PATH },
            { name: res.tracker.name, path: trackerPath(res.tracker.slug) },
          ])) }} />
          {faq && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(faq) }} />}
          <TrackerPage t={res.tracker} reference={res.tracker.reference
            ? <TrackerReference r={res.tracker.reference} near={await getNearReference(res.tracker.slug)} /> : undefined} />
        </>
      ) : (
        <div className="mx-auto max-w-3xl px-4 py-12"><NewsEmpty failed /></div>
      )}
    </MarketingShell>
  )
}
