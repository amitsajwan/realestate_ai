import React from 'react'
import Link from 'next/link'
import MarketingShell from '@/components/marketing/MarketingShell'
import { breadcrumbJsonLd, jsonLdString } from '@/lib/marketing/seo'
import type { MarketingConfig } from '@/lib/marketing/config'
import { TEAM } from '@/lib/brand'
import { POLICIES_UPDATED_ISO, POLICY_LINKS } from '@/lib/news/policies'
import { contentDateLabel } from '@shared/marketing/dates'

export const policyStyle = {
  h2: 'text-2xl font-semibold tracking-tight text-slate-900',
  p: 'mt-3 leading-relaxed text-slate-800',
  ul: 'mt-3 list-disc space-y-2 pl-6 leading-relaxed text-slate-800',
  a: 'font-semibold text-[#0f2340] underline underline-offset-2',
}

/** The frame every newsroom policy page shares (lib/news/policies): its heading, who signs it and when it last changed, its
 *  sections, then the other policies. Signed by the Avasetu team; no person is named (owner's rule). */
export default function PolicyPage({ cfg, path, title, crumb, lead, children, testId }: {
  cfg: MarketingConfig; path: string; title: string; crumb: string; lead: React.ReactNode; children: React.ReactNode; testId: string
}) {
  const ld = [
    {
      '@context': 'https://schema.org', '@type': 'WebPage', name: title, url: cfg.siteUrl + path, inLanguage: 'en-IN', dateModified: POLICIES_UPDATED_ISO,
      author: { '@type': 'Organization', name: `${cfg.businessName} team` },
      publisher: { '@id': cfg.siteUrl + '/#organization' },
    },
    breadcrumbJsonLd(cfg.siteUrl, [{ name: 'Home', path: '/' }, { name: 'News', path: '/news' }, { name: crumb, path }]),
  ]
  return (
    <MarketingShell>
      {ld.map((x, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(x) }} />)}
      <article className="mx-auto max-w-3xl px-4 py-10 sm:py-14" data-testid={testId}>
        <p className="text-sm"><Link href="/news" className={policyStyle.a}>Pune property news</Link></p>
        <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">{title}</h1>
        <p className="mt-3 text-sm text-slate-700" data-testid="policy-byline">
          By the {TEAM} &middot; Updated <time dateTime={POLICIES_UPDATED_ISO}>{contentDateLabel(POLICIES_UPDATED_ISO)}</time>
        </p>
        <div className="mt-4 text-lg leading-relaxed text-slate-800">{lead}</div>
        {children}
        <nav aria-label="Our newsroom policies" className="mt-12 border-t border-slate-200 pt-5">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-600">Our newsroom policies</h2>
          <ul className="mt-1 flex list-none flex-wrap gap-x-5 p-0 text-sm">
            {POLICY_LINKS.filter((l) => l.href !== path).map((l) => (
              <li key={l.href}><Link href={l.href} className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-4">{l.label}</Link></li>
            ))}
          </ul>
        </nav>
      </article>
    </MarketingShell>
  )
}
