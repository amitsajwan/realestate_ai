import React, { Suspense } from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound, permanentRedirect } from 'next/navigation'
import MarketingShell from '@/components/marketing/MarketingShell'
import { comingSoonFor } from '@/components/site/ComingSoonBand'
import ComingSoonDock from '@/components/site/ComingSoonDock'
import HotStrip from '@/components/site/HotStrip'
import { COMING_SOON_DOCK_SHOWN, HOT_STRIP_SHOWN } from '@/lib/site/shown'
import StickyJoinBar from '@/components/marketing/StickyJoinBar'
import AskPrompt from '@/components/site/AskPrompt'
import BuilderLogoMark from '@/components/site/BuilderLogoMark'
import ContactButtons from '@/components/site/ContactButtons'
import EnquiryForm from '@/components/site/EnquiryForm'
import ProjectCard from '@/components/site/ProjectCard'
import ProjectDetails from '@/components/site/ProjectDetails'
import WebFactsBox from '@/components/site/WebFactsBox'
import { BRAND_NAME } from '@/lib/brand'
import { getMarketingConfig } from '@/lib/marketing/config'
import { localityByName } from '@/lib/marketing/localities'
import { breadcrumbJsonLd, jsonLdString } from '@/lib/marketing/seo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { getCatalog, getCatalogProject, getPropertyFacts } from '@/lib/site/api'
import { getFacets } from '@/lib/site/facets'
import RegisterProjectPage, { ASK_NOTE, type Around } from '@/components/site/RegisterProjectPage'
import { getPlaceResearch, getProjectResearch } from '@/lib/site/research'
import { pageMetadata } from '@/lib/marketing/seo'
import { getRegisterProject, getRegisterProjectByRegno, homesOf, longDay, offerPrice, pointsOf, registerOfListing, type RegisterProject } from '@/lib/site/register'
import ListThisProject from '@/components/site/ListThisProject'
import { searchDescription, searchTitle } from '@/lib/site/projectSeo'
import type { Offer } from '@/lib/site/register'
import { bhkRange, mainAgent, priceRange, projectLead, projectWhatsAppMessage } from '@/lib/site/projects'
import { catalogProjectMetadata, projectJsonLd } from '@/lib/site/seo'
import { chatWhatsAppUrl, showDirectContact, whatsappLink } from '@/lib/site/links'
import { agentPath } from '@/lib/site/slug'
import { PROJECT_CTA } from '@/lib/site/strings'
import { catalogFaq, getWebFacts } from '@/lib/site/webfacts'
import { catalogAnswer, projectUpdated } from '@/lib/site/projectFacts'
import ProjectPoints, { HomeSizes } from '@/components/site/ProjectPoints'
import { getProfile } from '@/lib/site/profile'
import ProjectProfile from '@/components/site/ProjectProfile'
import type { CatalogProject } from '@/lib/site/types'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { projectPath } from '@/lib/site/paths'

// ISR: each project page is rendered on its first visit and kept (nothing here reads cookies or headers)
export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)
export const dynamicParams = true
/** No pages at build time; an empty list (with dynamicParams) makes every slug a cached, revalidated page instead of a dynamic render. */
export async function generateStaticParams(): Promise<{ slug: string }[]> {
  return []
}

type Props = { params: Promise<{ slug: string }> }

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+){0,15}$/
// House Deal's catalog pages, taken down 2026-10-20 (owner: their old pictures and projects go): each address goes to the
// project's own MahaRERA page (Rohan Abhilasha is not in our register: the Wagholi list)
const RETIRED: Record<string, string> = {
  'goyal-my-home': '/projects/my-home-upper-kharadi',
  'amco-equa': '/projects/equa-wagholi',
  'anshul-medora': '/projects/anshul-medora-c-building-wagholi',
  'triaa-kosmic-kourtyard': '/projects/kosmic-kourtyard-phase-2-wagholi',
  'rohan-abhilasha': '/pune/wagholi',
}

async function load(params: Props['params']): Promise<CatalogProject | null> {
  const { slug } = await params
  if (!SLUG.test(slug)) return null
  try {
    return await getCatalogProject(slug)
  } catch (e) {
    // the agent catalog could not be reached (a restart, a timeout): our own register page still serves the project when it has
    // one; only with neither does the temporary-error page show (never a 404)
    if (await getRegisterProject(slug).catch(() => null)) return null
    throw e
  }
}

/** A project with no agent listing yet: Avasetu's own page from the MahaRERA register (docs/plan/project-pages.md). */
async function loadRegister(params: Props['params']) {
  const { slug } = await params
  return SLUG.test(slug) ? getRegisterProject(slug) : null
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const p = await load(params)
  const listed = p && p.agents.length ? await registerOfListing(p) : null
  if (p && p.agents.length && !listed) return catalogProjectMetadata(p, priceRange(p) + ', ' + bhkRange(p.bhk_options), await getWebFacts(p.rera_no))
  const r = listed ?? await loadRegister(params)
  if (!r) return { title: 'Project not found', robots: { index: false } }
  // the first builder picture is the preview of a shared link and the page's image in search, else the brand card
  const photo = r.profile?.photos?.find((x) => (x.source ?? 'builder') === 'builder' && x.url.startsWith('/') && x.width && x.height)
  // an agent's live price sheet is the page's price, so the search result quotes it too (the same fetch as the page's)
  const facts = await getPropertyFacts({ rera: r.regno, project: r.name, locality: r.area?.name }).catch(() => null)
  const price = r.plotted ? null : offerPrice((facts as unknown as { offer?: Offer } | null)?.offer)
  const meta = pageMetadata(getMarketingConfig(), {
    title: searchTitle(r, price),
    description: searchDescription(r, price),
    path: projectPath(r),
    ...(photo ? { image: { path: photo.url, width: photo.width as number, height: photo.height as number, alt: photo.alt } } : {}),
  })
  // thin pages stay out of search until filled in; a listed project's page was in search already and stays (owner: never prune)
  return r.indexable || listed ? meta : { ...meta, robots: { index: false, follow: true } }
}

/** "Around this project": the project's research and its place's page flags. Research is an extra: an outage or nothing
 *  measured yet leaves the section out, never the page. */
async function aroundOf(slug: string): Promise<Around | null> {
  const got = await getProjectResearch(slug).catch(() => null)
  const project = got?.ok ? got.data : null
  if (!project) return null
  const place = await getPlaceResearch(project.place, true).catch(() => null)
  return { project, pages: place?.ok ? place.data?.pages ?? null : null }
}

/** Avasetu's project page drawn from the register record: every project's one layout, agent-listed or not. */
async function RegisterView({ r }: { r: RegisterProject }) {
  const [facts, around] = await Promise.all([getPropertyFacts({ rera: r.regno, project: r.name, locality: r.area?.name }).catch(() => null), aroundOf(r.slug)])
  return (
    // the hot banner sits under the hero here, not over it: above, it advertised another project before this one (2026-12-05)
    <MarketingShell hot={false} stickyBar>
      <RegisterProjectPage p={r} siteUrl={getMarketingConfig().siteUrl} facts={facts} whatsappUrl={chatWhatsAppUrl()}
        lists={r.pune_place ? (await getFacets()).filter((f) => f.place === r.pune_place?.key && f.indexable && !f.builder) : []} around={around}
        afterHero={HOT_STRIP_SHOWN ? <Suspense fallback={null}><HotStrip area={r.area?.slug} exclude={r.slug} /></Suspense> : null} />
      {COMING_SOON_DOCK_SHOWN && <ComingSoonDock items={await comingSoonFor(r.pune_place?.key)} bottomBar />}
    </MarketingShell>
  )
}

export default async function SharedProjectPage({ params }: Props) {
  const { slug } = await params
  if (RETIRED[slug]) permanentRedirect(RETIRED[slug])
  const p = await load(params)
  if (!p || !p.agents.length) {
    const r = await loadRegister(params)
    if (!r) notFound()
    // an agent lists this project: its shared page (with the agents) is the project's page
    const regnos = new Set([r.regno, ...(r.towers ?? []).map((t) => t.regno)])   // any tower of the project
    const listed = (await getCatalog()).find((x) => regnos.has(x.rera_no) && x.agents.length)
    // one redirect to where the project lives, never a chain: a tower's or an old address went to its primary's page and then on
    // to the shared page (docs/plan/one-project-one-page.md 1d)
    if (listed) permanentRedirect(projectPath(listed))
    if (r.slug !== slug) permanentRedirect(projectPath(r))
    return <RegisterView r={r} />
  }
  if (p.slug !== slug) permanentRedirect(projectPath(p)) // an agent's own slug for the same project
  // an agent-listed project with a register record has the same page as every other project, at its listed address; the
  // partner agent is named on it from their price sheet ("Listed by House Deal"). The catalog layout below is only for a listing
  // whose MahaRERA number the register does not have (or a moment the register cannot be read).
  const listedRegister = await registerOfListing(p)
  if (listedRegister) return <RegisterView r={listedRegister} />
  const cfg = getMarketingConfig()
  const main = mainAgent(p)
  const lead = projectLead(p)
  const url = cfg.siteUrl + projectPath(p)
  const msg = projectWhatsAppMessage(p, url)
  const wa = showDirectContact() ? whatsappLink(lead.phone, msg) : null
  const askNote = lead.slug === main.slug ? `An enquiry here goes to ${main.name}.` : ASK_NOTE
  const area = localityByName(p.locality)
  const others = (await getCatalog()).filter((x) => x.slug !== p.slug)
  const similar = [...others.filter((x) => x.locality === p.locality), ...others.filter((x) => x.locality !== p.locality)].slice(0, 3)
  const [web, profile, comingSoon, register] = await Promise.all([getWebFacts(p.rera_no), getProfile(p.rera_no), comingSoonFor(area?.slug),
    Promise.resolve().then(() => getRegisterProjectByRegno(p.rera_no)).catch(() => null)])
  // the builder's logo is read once per builder for the register (backend areastats/logos.py)
  const logo = register?.builder?.logo ?? null
  const faq = catalogFaq(p, web)
  // the dated answer AI answers and snippets quote (lib/site/projectFacts), and the page's own last change
  const answer = catalogAnswer(p)
  const updated = projectUpdated(p)
  const ld = [
    projectJsonLd(p, url),
    { '@context': 'https://schema.org', '@type': 'FAQPage',
      mainEntity: faq.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) },
    breadcrumbJsonLd(cfg.siteUrl, [
      { name: 'Home', path: '/' }, { name: 'Projects', path: '/projects' }, { name: p.name, path: projectPath(p) },
    ]),
    ...(updated ? [{ '@context': 'https://schema.org', '@type': 'WebPage', url, name: p.name, dateModified: updated }] : []),
  ]

  return (
    <MarketingShell hot={{ area: area?.slug, exclude: p.slug }} stickyBar>
      <div className="mx-auto max-w-5xl space-y-8 px-4 py-8 sm:py-10" style={AVASETU_SITE_VARS}>
        {ld.map((x, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(x) }} />)}
        <nav aria-label="Breadcrumb" className="text-sm">
          <Link href="/projects" className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2">All projects</Link>
          {area && <> <span aria-hidden className="px-1 text-slate-400">/</span> <Link href={areaGuidePath(area.slug)} className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2">{area.name}</Link></>}
        </nav>

        <header id="project-hero">
          <p className="text-sm font-bold uppercase tracking-wide text-[var(--site-accent-text)]">{p.locality}, Pune</p>
          <h1 className="mt-1 text-3xl font-extrabold leading-tight text-slate-900">{p.name}</h1>
          {logo && <div className="mt-3"><BuilderLogoMark logo={logo} name={p.builder} /></div>}
          <ListThisProject regno={p.rera_no} />
          <p className="mt-1 text-slate-600">by {p.builder}{p.rera?.promoter ? ` (promoter on MahaRERA: ${p.rera.promoter})` : ''}</p>
          <p className="mt-3 text-2xl font-extrabold text-[var(--site-primary)]">{priceRange(p)} <span className="text-base font-semibold text-slate-700">· {bhkRange(p.bhk_options)}</span></p>
          {p.positioning && <p className="mt-2 max-w-2xl text-lg text-slate-800">{p.positioning}</p>}
          <p className="mt-3 max-w-3xl leading-relaxed text-slate-900" data-testid="project-answer">{answer}</p>
          {updated && <p className="mt-1 text-sm text-slate-600">Updated {longDay(updated)}</p>}
          {area && (
            <p className="mt-2 text-sm">
              <Link href={areaGuidePath(area.slug)} className="inline-flex min-h-[44px] items-center font-semibold text-[var(--site-primary)] underline underline-offset-2">
                Buyer guide to {area.name}: who it suits, commute and what to check
              </Link>
            </p>
          )}
          <a href="#enquire" className="mt-4 inline-flex min-h-[48px] items-center rounded-full bg-[#f0b440] px-6 font-bold text-[#0f2340] no-underline">
            {PROJECT_CTA.full}
          </a>
          <div className="mt-3 max-w-sm">
            <ContactButtons agentSlug={lead.slug} phone={lead.phone ?? undefined} waMessage={msg} size="md" />
          </div>
        </header>

        <ProjectProfile profile={profile} name={p.name}
          lead={{ agentSlug: lead.slug, agentName: BRAND_NAME, agentPhone: lead.phone, topic: `${p.name} (${p.rera_no})`, waMessage: msg }} />

        {register && pointsOf(register).length ? <ProjectPoints p={register} updated={updated} booked={homesOf(register).dated} /> : null}
        <HomeSizes sizes={register?.home_sizes} name={p.name} />

        <ProjectDetails p={p} agentName={main.name} />

        <AskPrompt name={p.name} note={askNote} whatsappUrl={wa} />

        <WebFactsBox web={web} name={p.name} />

        <section aria-labelledby="faq-title">
          <h2 id="faq-title" className="text-xl font-bold">Questions buyers ask about {p.name}</h2>
          <div className="mt-3 space-y-2">
            {faq.map((f) => (
              <details key={f.q} className="rounded-xl border border-slate-200 bg-white p-3">
                <summary className="min-h-[44px] cursor-pointer py-2 font-semibold text-slate-900">{f.q}</summary>
                <p className="mt-1 text-slate-800">{f.a}</p>
              </details>
            ))}
          </div>
        </section>

        <section aria-labelledby="agents-title">
          <h2 id="agents-title" className="text-xl font-bold">{p.agents.length > 1 ? 'Agents for this project' : 'Agent for this project'}</h2>
          <ul className="mt-3 grid list-none gap-3 p-0 sm:grid-cols-2">
            {p.agents.map((a) => (
              <li key={a.slug} className="rounded-2xl border border-slate-200 p-4">
                <p className="font-bold">{a.name}</p>
                <Link href={agentPath(a.slug, 'projects/' + a.project_slug)} className="mt-1 inline-flex min-h-[44px] items-center font-semibold text-[var(--site-primary)] underline underline-offset-2">
                  {p.name} on {a.name}&apos;s page
                </Link>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-600">{askNote}</p>
        </section>

        {similar.length > 0 && (
          <section aria-labelledby="similar-title">
            <h2 id="similar-title" className="text-xl font-bold">Other projects</h2>
            <ul className="mt-3 grid list-none gap-4 p-0 sm:grid-cols-2 lg:grid-cols-3">
              {similar.map((x) => <li key={x.slug}><ProjectCard p={x} href={projectPath(x)} /></li>)}
            </ul>
          </section>
        )}

        <EnquiryForm agentSlug={lead.slug} agentName={BRAND_NAME} agentPhone={lead.phone ?? undefined} topic={`${p.name} (${p.rera_no})`} waMessage={msg} id="enquire"
          title={PROJECT_CTA.formTitle(p.name)} submitLabel={PROJECT_CTA.full} />
      </div>
      {COMING_SOON_DOCK_SHOWN && <ComingSoonDock items={comingSoon} bottomBar />}
      <StickyJoinBar watchId="project-hero" formId="enquire" label={PROJECT_CTA.short} whatsappUrl={wa} whatsappLabel="WhatsApp" />
    </MarketingShell>
  )
}
