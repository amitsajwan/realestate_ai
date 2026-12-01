import type { Metadata } from 'next'
import type { MarketingConfig } from './config'
import { LOGO, TAGLINE } from '@/lib/brand'
import { policyJsonLd } from '@/lib/news/policies'
import { clipWords } from '@/lib/site/format'

export interface PageMeta {
  title: string
  description: string
  path: string
  /** Path under /public, e.g. /landing/30-home-actions.jpg */
  image?: { path: string; width: number; height: number; alt: string }
  /** Kept out of search, links still followed: a page people reach from our own links, not one that should answer a search */
  noindex?: boolean
}

export function pageMetadata(cfg: MarketingConfig, m0: PageMeta): Metadata {
  // every description fits what Google shows, cut at a sentence or a word: ~40 pages ran to 163-300 characters and were cut
  // mid-phrase in results (2026-12-01 audit: area comparisons, the tracker, insights, the home plan, agents, guides)
  const m = { ...m0, description: m0.description && clipWords(m0.description) }
  const url = cfg.siteUrl + (m.path === '/' ? '' : m.path)
  // every page gets a brand preview so a shared link (Facebook, WhatsApp) shows a card, not a bare title
  const img = m.image ?? { path: '/brand/og.jpg', width: 1200, height: 630, alt: cfg.businessName + ': ' + TAGLINE }
  const image = { url: cfg.siteUrl + img.path, width: img.width, height: img.height, alt: img.alt }
  return {
    title: m.title,
    description: m.description,
    alternates: { canonical: url },
    openGraph: {
      title: m.title, description: m.description, url, siteName: cfg.businessName, type: 'website', locale: 'en_IN',
      images: image ? [image] : undefined,
    },
    twitter: { card: image ? 'summary_large_image' : 'summary', title: m.title, description: m.description, images: image ? [image.url] : undefined },
    ...(m.noindex ? { robots: { index: false, follow: true } } : {}),
  }
}

/** Organization structured data. Only facts we actually have: name, url, description, and contact when configured. */
export function organizationJsonLd(cfg: MarketingConfig, description: string, sameAs?: string[]): Record<string, unknown> {
  const contact: Record<string, unknown>[] = []
  if (cfg.email) contact.push({ '@type': 'ContactPoint', contactType: 'customer support', email: cfg.email })
  return {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: cfg.businessName,
    url: cfg.siteUrl,
    logo: cfg.siteUrl + LOGO.icon512,
    description,
    areaServed: { '@type': 'City', name: 'Pune' },
    sameAs: sameAs && sameAs.length ? sameAs : undefined,
    contactPoint: contact.length ? contact : undefined,
    // our published policies (lib/news/policies, 2026-11-28): editorial policy, corrections, how we check facts, and how we make
    // money. Until then publishingPrinciples was /about#how-we-check. `masthead` is for news outlets only (NewsMediaOrganization),
    // so the news pages' publisher carries it and this Organization does not.
    ...policyJsonLd(cfg.siteUrl, false),
  }
}

/** JSON for a <script type="application/ld+json">; escapes "<" so content can't close the tag. */
export function jsonLdString(obj: Record<string, unknown>): string {
  return JSON.stringify(obj).replace(/</g, '\\u003c')
}

export interface Crumb { name: string; path: string }

/** BreadcrumbList for the trail a page shows (Home > Area guides > Kharadi). Paths are site-relative. */
export function breadcrumbJsonLd(siteUrl: string, crumbs: Crumb[]): Record<string, unknown> {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: crumbs.map((c, i) => ({ '@type': 'ListItem', position: i + 1, name: c.name, item: siteUrl + (c.path === '/' ? '' : c.path) })),
  }
}

/** Article data for a buyer guide we wrote ourselves: what the page shows, nothing more. */
export function articleJsonLd(cfg: MarketingConfig, a: { title: string; summary: string; path: string; updated: string }): Record<string, unknown> {
  return {
    '@context': 'https://schema.org',
    '@type': 'Article',
    headline: a.title.slice(0, 110),
    description: a.summary,
    inLanguage: 'en-IN',
    mainEntityOfPage: cfg.siteUrl + a.path,
    dateModified: a.updated,
    author: { '@type': 'Organization', name: `${cfg.businessName} team`, url: cfg.siteUrl },
    publisher: { '@type': 'Organization', name: cfg.businessName, url: cfg.siteUrl, logo: { '@type': 'ImageObject', url: cfg.siteUrl + LOGO.icon512 } },
    image: [cfg.siteUrl + '/brand/og.jpg'],
    isAccessibleForFree: true,
  }
}
