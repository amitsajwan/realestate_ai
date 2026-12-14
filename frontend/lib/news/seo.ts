import type { Metadata } from 'next'
import type { MarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { LOGO } from '@/lib/brand'
import { isGoogleRedirect, newsPath, storyKind, type NewsItem } from './data'
import { policyJsonLd } from './policies'

const clip = (s: string, n: number) => (s.length <= n ? s : s.slice(0, n - 1).replace(/\s+\S*$/, '') + '…')

/** A news title within NEWS_TITLE_MAX: the headline whole when it fits; else up to its last clause break (", " ": " " – ") that
 *  still says something (45+ characters); else its whole words without a dangling "for" or "the", never a "…". Titles cut mid-sentence with "…" ("Two new Pune Metro
 *  Pink Line stations open, 19 of 23 now…") were on page one and rarely clicked (Search Console, 2026-12-14). */
export const NEWS_TITLE_MAX = 70
const DANGLING = /\s+(?:a|an|the|of|for|to|in|on|at|by|with|and|but|or|its|their|is|are|was)$/i
export function newsTitle(headline: string, max: number = NEWS_TITLE_MAX): string {
  const h = headline.trim()
  if (h.length <= max) return h
  const head = h.slice(0, max + 1)
  const breaks = [...head.matchAll(/(?:,|:|;| –| —| -) /g)].map((m) => m.index!).filter((i) => i >= 45 && i <= max)
  if (breaks.length) return h.slice(0, breaks[breaks.length - 1]).trim()
  // whole words up to max: the cut at max+1 keeps a word that ends exactly at max; one long word is cut at max
  let cut = /\s/.test(h.slice(0, max + 1)) ? h.slice(0, max + 1).replace(/\s+\S*$/, '') : h.slice(0, max)
  while (DANGLING.test(cut)) cut = cut.replace(DANGLING, '')
  return cut.replace(/[\s,:;–—-]+$/, '')
}

/** Page metadata for one news item. The shared preview is our own card, so a link on Facebook or WhatsApp shows us, not Google. */
export function newsMetadata(cfg: MarketingConfig, item: NewsItem): Metadata {
  const path = newsPath(item.id) // the canonical address: always the current slug, also when an old one was opened
  const description = clip(item.summary || item.headline, 160)
  // a search result shows about 65 characters: the brand only when the headline leaves room for it
  // every weekly digest is headed "Kharadi and Wagholi this week": its title says which week, or all of them share one title in
  // search (two found 2026-12-01)
  const day = /^digest-/.test(item.id) ? newsDates(item).published : undefined
  const headline = day
    ? `${item.headline}, ${new Date(day).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' })}`
    : item.headline
  const branded = `${headline} | ${cfg.businessName}`
  const title = branded.length <= 65 ? branded : newsTitle(headline)
  const base = pageMetadata(cfg, { title, description, path })
  const images = newsImages(item)
  const url = cfg.siteUrl + path
  return {
    ...base,
    openGraph: {
      title: item.headline, description, url, siteName: cfg.businessName, type: 'article', locale: 'en_IN',
      publishedTime: newsDates(item).published, modifiedTime: newsDates(item).modified, section: item.pillar_label,
      images: images.length ? images : base.openGraph?.images,
    },
    twitter: { card: 'summary_large_image', title: item.headline, description, images: images.length ? [images[0].url] : undefined },
  }
}

/** The item's own pictures, the wide one first: Google Discover shows a story as a large card only from a picture 1200 px or
 *  wider, and link previews take the first; the square social card follows, so the structured data offers both shapes. */
export function newsImages(item: NewsItem): Array<{ url: string; width: number; height: number; alt: string }> {
  const out = []
  if (item.image_wide_url) out.push({ url: item.image_wide_url, width: 1200, height: 675, alt: item.headline })
  if (item.image_url) out.push({ url: item.image_url, width: 1080, height: 1080, alt: item.headline })
  return out
}

/** An ISO time with its zone. The backend sends UTC without one ("2026-11-28T15:53:14.609000"), which a reader may take as
 *  India time, 5.5 hours off: a news date must say Z. A date alone or a time that has a zone passes as it is. */
export function isoUtc(t: string | null | undefined): string | undefined {
  if (!t) return undefined
  if (!/T\d/.test(t) || /(Z|[+-]\d\d:?\d\d)$/.test(t)) return t
  return t.replace(/(\.\d{3})\d+$/, '$1') + 'Z'
}

/** Published first, then the latest of it, the story's own date and its corrections as modified: a story re-dated by its
 *  source must never look modified before it was published (2026-11-28: published 28 Nov, "modified" 23 Nov, the source
 *  report's day), and a corrected story says it changed (2026-12-04, N6: dateModified had always equalled datePublished). */
export function newsDates(item: Pick<NewsItem, 'published_at' | 'as_of' | 'corrections'>): { published?: string; modified?: string } {
  const published = isoUtc(item.published_at ?? item.as_of)
  if (!published) return { published, modified: published }
  const later = [item.as_of, ...(item.corrections ?? []).map((c) => c.date)]
    .map((d) => (d ? isoUtc(d) : undefined))
    .filter((d): d is string => !!d && !Number.isNaN(Date.parse(d)))
    .reduce((best, d) => (Date.parse(d) > Date.parse(best) ? d : best), published)
  return { published, modified: later }
}

/** A correction's date for the markup: a day stays a day, a time gets its zone. */
const correctionDate = (d: string): string | undefined => (/^\d{4}-\d{2}-\d{2}/.test(d) ? isoUtc(d) : undefined)

/** schema.org markup that says what the story is (2026-11-28, `storyKind`):
 *  - report (and older stories): our own summary of someone else's report, `creativeWorkStatus` Summary, the source named in
 *    isBasedOn. The original link is included only when it is a real article address, never a Google redirect.
 *  - analysis: an AnalysisNewsArticle, still based on that report, with facts we checked ourselves; not a summary.
 *  - data: our own reporting from official records, cited in `citation`: no outlet behind it, so no isBasedOn and no Summary.
 *  The publisher is a NewsMediaOrganization carrying our published policies, and corrections are listed as CorrectionComments. */
export function newsJsonLd(cfg: MarketingConfig, item: NewsItem): Record<string, unknown> {
  const kind = storyKind(item)
  const source: Record<string, unknown> | undefined = item.source_name && kind && kind !== 'data' ? {
    '@type': 'NewsArticle', name: `${item.source_name} report`, publisher: { '@type': 'Organization', name: item.source_name },
    url: item.source_url && !isGoogleRedirect(item.source_url) ? item.source_url : undefined,
  } : undefined
  const citation = item.records?.map((r) => ({ '@type': 'CreativeWork', name: r.name, url: r.url ?? undefined }))
  const abstract = kind === 'data'
    ? `Written by the ${cfg.businessName} team from our own reading of the official records listed in citation.`
    : kind === 'analysis'
      ? `Written by the ${cfg.businessName} team from the report named in isBasedOn, with facts we checked ourselves against MahaRERA and Google Maps.`
      : `A short summary written by the ${cfg.businessName} team. The facts are from the source named in isBasedOn.`
  return {
    '@context': 'https://schema.org',
    '@type': kind === 'analysis' ? 'AnalysisNewsArticle' : 'NewsArticle',
    headline: clip(item.headline, 110),
    description: clip(item.summary || item.headline, 300),
    abstract,
    articleSection: item.pillar_label,
    inLanguage: 'en-IN',
    mainEntityOfPage: cfg.siteUrl + newsPath(item.id),
    url: cfg.siteUrl + newsPath(item.id),
    datePublished: newsDates(item).published,
    dateModified: newsDates(item).modified,
    image: newsImages(item).length ? newsImages(item).map((i) => i.url) : undefined,
    author: { '@type': 'Organization', name: `${cfg.businessName} team`, url: `${cfg.siteUrl}/about/newsroom` },
    publisher: {
      '@type': 'NewsMediaOrganization', name: cfg.businessName, url: cfg.siteUrl, logo: { '@type': 'ImageObject', url: cfg.siteUrl + LOGO.icon512 },
      ...policyJsonLd(cfg.siteUrl),
    },
    isBasedOn: source,
    citation: citation?.length ? citation : undefined,
    contentLocation: item.areas.length ? item.areas.map((a) => ({ '@type': 'Place', name: `${a.name}, Pune` })) : undefined,
    creativeWorkStatus: kind === 'report' || kind === null ? 'Summary' : undefined,
    correction: item.corrections?.length
      ? item.corrections.map((c) => ({ '@type': 'CorrectionComment', text: c.text, datePublished: correctionDate(c.date) }))
      : undefined,
    isAccessibleForFree: true,
  }
}
