import React, { Fragment } from 'react'
import LaunchDrive, { hasDrive } from '@/components/site/LaunchDrive'
import LaunchProjects from '@/components/site/LaunchProjects'
import LaunchSite from '@/components/site/LaunchSite'
import TrackingBeacon from '@/components/site/TrackingBeacon'
import { HOUSE_AGENT_SLUG } from '@/lib/brand'
import { longDay } from '@/lib/site/register'
import type { BeingBuiltBlock, CommuteBlock, ProfileBlock, SchoolsBlock } from '@/lib/site/research'
import { areaOnly, type Launch } from '@/lib/site/launch'
import type { LaunchLists } from '@/lib/site/launchLists'

/**
 * What is known of a launch MahaRERA has not registered, in the launch page's design (docs/plan/launch-pages.md). RERA bars
 * advertising such a project or collecting interest in it, so this page asks for nothing: no form, chat, call or WhatsApp button,
 * pin, address or directions to the sales office, price, or builder's logo. It does not sell the project either
 * (owner, 2026-12-30: "lets not sell it yet", "as per guidelines"): the homes, sizes and amenities read off sellers' sites
 * (`brief`) are left to the launch page, and this one gives the announced land, what is not known, and the area as measured.
 *
 * It says it is Avasetu's and links the builder's other projects and the area's to their own pages there, each with its MahaRERA
 * number (owner, 2026-12-30: "link with avasetu", which replaces "don't show avasetu" of that morning). Those are registered; the
 * line above them says this one is not. The footer's "Not the developer's own website" stays: on a domain with the builder's name,
 * the page would otherwise pass as the builder's.
 */
export default function LaunchInfoPage({ launch, lists, siteUrl, schools, commute, profile, beingBuilt }: {
  launch: Launch; lists: LaunchLists; siteUrl: string; schools: SchoolsBlock | null; commute: CommuteBlock | null
  profile?: ProfileBlock | null; beingBuilt?: BeingBuiltBlock | null
}) {
  const { name } = launch
  const around = nearest(profile)
  const hasArea = around.length > 0 || !!beingBuilt?.projects
  const nav = [['#known', 'What is known'], ['#site', 'Map and satellite'],
    ...(hasArea ? [['#area', 'The area']] : []),
    ...(hasDrive(schools, commute) ? [['#location', 'Drive times']] : []),
    ...(lists.builder.length + lists.nearby.length > 0 ? [['#projects', 'Other projects']] : []), ['#questions', 'Questions']]
  const wrap = 'mx-auto max-w-6xl scroll-mt-16 px-4 py-14 sm:py-20'
  const title = 'max-w-2xl text-3xl font-bold leading-tight tracking-tight text-[#0b2f26] sm:text-4xl'
  return (
    // data-surface="v2": as the other public pages, so the old phone styles do not repaint headings
    <div data-surface="v2" className="min-h-screen bg-white text-slate-900">
      <TrackingBeacon agentSlug={HOUSE_AGENT_SLUG} />
      <p className="bg-[#eef4ef] px-4 py-2 text-center text-sm font-semibold text-slate-800">
        For information only. Not launched yet. We will keep you updated.
      </p>
      <div className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-4">
          <span className="hidden flex-none text-lg font-bold text-[#0b2f26] lg:block">{name}</span>
          <nav aria-label="On this page" className="min-w-0 flex-1">
            <ul className="flex list-none gap-6 overflow-x-auto p-0">
              {nav.map(([href, label]) => (
                <li key={href} className="flex-none">
                  <a href={href} className="inline-flex min-h-[52px] items-center text-sm font-medium text-slate-800 no-underline">{label}</a>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </div>

      <header className="relative bg-[#0b2f26] text-white">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/area/kharadi-skyline.jpg" alt="Offices and towers in Kharadi, seen across the river" fetchPriority="high" className="absolute inset-0 h-full w-full object-cover" />
        <div aria-hidden="true" className="absolute inset-0 bg-[#0b2f26]/70 lg:bg-transparent lg:bg-gradient-to-r lg:from-[#0b2f26]/95 lg:via-[#0b2f26]/75 lg:to-[#0b2f26]/20" />
        <div className="relative mx-auto max-w-6xl px-4 py-16 lg:py-24">
          <p className="font-semibold text-[#d9f07a]">Upper Kharadi, Pune</p>
          <h1 className="mt-3 text-5xl font-bold leading-none tracking-tight text-white sm:text-7xl">{name}</h1>
          <p className="mt-5 max-w-lg text-lg text-white/90">
            What has been announced, the ground from above, and the area around it.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <a href="#known" className="inline-flex min-h-[48px] items-center justify-center rounded-full bg-[#d9f07a] px-6 font-bold text-[#0b2f26] no-underline">What is known</a>
            <a href="#site" className="inline-flex min-h-[48px] items-center justify-center rounded-full border border-white/70 px-6 font-semibold text-white no-underline">Map and satellite</a>
          </div>
          <p className="mt-7 text-sm text-white/90">
            Not Godrej Properties&apos; website. We take no enquiries or bookings for this project.
          </p>
          <p className="mt-1 text-sm text-white/90">
            Photo: Kharadi today, not the project. <a href="https://commons.wikimedia.org/wiki/File:Kharadi_Skyline.jpg" className="text-white underline">Akshit 77</a>, CC BY-SA 4.0.
          </p>
        </div>
      </header>

      <section id="known" aria-labelledby="known-title" className={wrap}>
        <h2 id="known-title" className={title}>What is known so far</h2>
        <p className="mt-4 max-w-3xl text-lg text-slate-700">{launch.land}</p>
        <p className="mt-2 text-sm text-slate-600">
          Sources:{' '}
          {launch.landSources.map((s, i) => (
            <Fragment key={s.url}>{i > 0 && '; '}<a href={s.url} rel="noopener noreferrer" className="underline">{s.name}</a></Fragment>
          ))}
        </p>
        <h3 className="mt-10 text-xl font-bold text-[#0b2f26]">Not known yet</h3>
        <p className="mt-2 max-w-3xl text-slate-700">
          The number of towers and homes, their sizes, the cost, the amenities and the completion date. We have found nothing official
          on any of them, so this page gives no figures.
        </p>
      </section>

      <section id="site" aria-labelledby="site-title" className={wrap}>
        <h2 id="site-title" className={title}>Upper Kharadi from above</h2>
        <LaunchSite site={areaOnly(launch.site)} name={name} office={false} />
      </section>

      {hasArea && (
        <section id="area" aria-labelledby="area-title" className={wrap}>
          <h2 id="area-title" className={title}>What is around Upper Kharadi</h2>
          {!!beingBuilt?.projects && (
            <p className="mt-4 max-w-3xl text-slate-700">
              {beingBuilt.projects.toLocaleString('en-IN')} projects with {beingBuilt.homes.toLocaleString('en-IN')} homes are being built in
              and around Upper Kharadi, due from {beingBuilt.due_from} to {beingBuilt.due_to}. Counted from government filings on {longDay(beingBuilt.updated)}.
            </p>
          )}
          {around.length > 0 && (
            <>
              <ul className="mt-6 grid list-none gap-x-10 p-0 sm:grid-cols-2">
                {around.map((n) => (
                  <li key={n.name} className="flex justify-between gap-4 border-t border-slate-200 py-3">
                    <span>{n.name}</span><span className="whitespace-nowrap text-slate-700">{n.km} km</span>
                  </li>
                ))}
              </ul>
              <p className="mt-2 text-sm text-slate-600">Distances from the middle of Upper Kharadi, not from the project.</p>
            </>
          )}
        </section>
      )}

      <LaunchDrive schools={schools} commute={commute} />

      <section id="questions" aria-labelledby="questions-title" className={wrap}>
        <h2 id="questions-title" className={title}>Questions buyers ask</h2>
        <div className="mt-6 max-w-3xl divide-y divide-slate-200 border-y border-slate-200">
          {questions(launch).map(([q, a]) => (
            <details key={q}>
              <summary className="min-h-[56px] cursor-pointer py-4 text-lg font-semibold">{q}</summary>
              <p className="pb-5 text-slate-700">{a}</p>
            </details>
          ))}
        </div>
      </section>

      {lists.builder.length + lists.nearby.length > 0 && (
        <div id="projects" className="scroll-mt-16">
          <p className="mx-auto max-w-6xl px-4 pb-6 text-slate-700">
            The projects below are registered with MahaRERA and open on Avasetu. {name} is not one of them.
          </p>
          <LaunchProjects id="builder" title={`Other ${launch.builderName} projects in Pune`} items={lists.builder} siteUrl={siteUrl}
            more={{ href: `${siteUrl}/builders/${launch.builder}`, label: `All ${launch.builderName} projects on Avasetu` }} />
          <LaunchProjects id="nearby" title="Also being built in Upper Kharadi" items={lists.nearby} siteUrl={siteUrl}
            more={{ href: `${siteUrl}/pune/${launch.areaKey.replace(/_/g, '-')}`, label: 'All projects in Upper Kharadi on Avasetu' }} />
        </div>
      )}

      <footer className="bg-[#0b2f26] py-10 text-sm text-white/90">
        <div className="mx-auto max-w-6xl space-y-2 px-4">
          <p className="text-base font-semibold text-white">Not the developer&apos;s own website.</p>
          <p>
            This page is not run, approved or paid for by Godrej Properties. It is for information only. It is not an advertisement, an
            offer or an invitation to book or buy a home in {name}.
          </p>
          <p>An information page by <a href={siteUrl} className="text-white underline">Avasetu</a>, a property site for Pune.</p>
          <p>Project and company names belong to their owners.</p>
          <p><a href="/privacy" className="text-white underline">Privacy</a></p>
        </div>
      </footer>
    </div>
  )
}

/** The two nearest of each kind of place people ask about, nearest first. */
function nearest(profile?: ProfileBlock | null): ProfileBlock['nearby'] {
  const kinds = new Map<string, number>()
  return [...(profile?.nearby ?? [])].sort((a, b) => a.km - b.km).filter((n) => {
    const seen = kinds.get(n.kind) ?? 0
    kinds.set(n.kind, seen + 1)
    return seen < 2
  })
}

function questions(launch: Launch): [string, string][] {
  return [
    ['Can I book a home or pay a token now?', 'No. It is not launched. Do not pay anyone a token or a booking amount for it.'],
    ['What homes will it have, and what will they cost?', 'We have found nothing official on either. Figures on other sites are not confirmed, so we leave them out.'],
    [`Is ${launch.name} the same as Godrej Ivara?`, 'No. Godrej Ivara is a separate project. Some property sites mix the two up.'],
    ['When will the homes be ready?', 'Not known yet. We have found no official date.'],
  ]
}
