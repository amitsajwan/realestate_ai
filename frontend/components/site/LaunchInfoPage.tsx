import React, { Fragment } from 'react'
import BuilderLogoMark from '@/components/site/BuilderLogoMark'
import LaunchSite from '@/components/site/LaunchSite'
import TrackingBeacon from '@/components/site/TrackingBeacon'
import { HOUSE_AGENT_SLUG } from '@/lib/brand'
import { readableName } from '@/lib/site/format'
import { cardPossession, longDay, type BuilderLogo, type RegisterListItem } from '@/lib/site/register'
import type { CommuteBlock, SchoolsBlock } from '@/lib/site/research'
import type { Launch } from '@/lib/site/launch'

const minutes = ([low, high]: [number, number]) => (low === high ? `${low}` : `${low} to ${high}`) + ' min'

/**
 * What is known of a launch MahaRERA has not registered (docs/plan/launch-pages.md). RERA bars advertising such a project or
 * collecting interest in it, so this page asks for nothing: no form, chat, call or WhatsApp button, directions to the
 * sales office, price or size, and it links to no page that takes an enquiry. Project names here are therefore plain text.
 */
export default function LaunchInfoPage({ launch, projects, logo, schools, commute }: {
  launch: Launch; projects: RegisterListItem[]; logo?: BuilderLogo | null; schools: SchoolsBlock | null; commute: CommuteBlock | null
}) {
  const card = 'rounded-2xl border border-slate-200 bg-white p-5 shadow-sm'
  return (
    // data-surface="v2": as the other public pages, so the old phone styles do not repaint headings
    <div data-surface="v2" className="min-h-screen bg-[#f7f4ee] text-slate-900">
      <TrackingBeacon agentSlug={HOUSE_AGENT_SLUG} />
      <p className="bg-white px-4 py-2 text-center text-sm font-semibold text-slate-800">
        An information page by Avasetu. This is not Godrej Properties&apos; website.
      </p>
      <header className="bg-[#0f2340] px-4 py-10 text-white sm:py-16">
        <div className="mx-auto max-w-3xl">
          <p className="text-sm font-semibold uppercase tracking-widest text-[#f0b440]">Upper Kharadi, Pune</p>
          <h1 className="mt-2 text-3xl font-bold leading-tight tracking-tight sm:text-5xl">{launch.info.title}</h1>
          <p className="mt-4 inline-block rounded-lg bg-[#f0b440] px-3 py-1 font-semibold text-[#0f2340]">
            Not yet registered on MahaRERA (searched {longDay(launch.info.checked)})
          </p>
          <p className="mt-3 max-w-xl text-slate-200">
            A project can&apos;t be advertised, booked or sold until MahaRERA registers it. We take no enquiries or bookings for
            it, and you should pay nothing to anyone for it until it has a registration number.
          </p>
        </div>
      </header>

      <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
        <section aria-labelledby="land-title" className={card}>
          <h2 id="land-title" className="text-xl font-bold">What Godrej has announced</h2>
          <p className="mt-2 text-slate-700">{launch.land}</p>
          <p className="mt-2 text-sm text-slate-600">
            Sources:{' '}
            {launch.landSources.map((s, i) => (
              <Fragment key={s.url}>
                {i > 0 && '; '}
                <a href={s.url} rel="noopener noreferrer" className="underline">{s.name}</a>
              </Fragment>
            ))}
          </p>
        </section>

        <section aria-labelledby="site-title" className={card}>
          <h2 id="site-title" className="text-xl font-bold">Where {launch.name} is</h2>
          <p className="mt-2 text-slate-700">
            Sellers call the project {launch.name}. Google Maps shows its experience centre here; the project&apos;s own boundary has not been published.
          </p>
          <LaunchSite site={launch.site} name={launch.name} directions={false} />
        </section>

        {projects.length > 0 && (
          <section aria-labelledby="registered-title" className={card}>
            <div className="flex flex-wrap items-center gap-3">
              {logo && <BuilderLogoMark logo={logo} name={launch.builderName} size="sm" />}
              <h2 id="registered-title" className="text-xl font-bold">{launch.builderName} projects already registered nearby</h2>
            </div>
            <ul className="mt-3 list-none divide-y divide-slate-100 p-0">
              {projects.map((row) => (
                <li key={row.slug} className="py-3">
                  <p className="font-bold">{readableName(row.marketed_name || row.name)}</p>
                  <p className="text-sm text-slate-600">
                    {[row.place_name, cardPossession(row) && `possession filed ${cardPossession(row)}`].filter(Boolean).join(' · ')}
                  </p>
                  <p className="break-all font-mono text-xs text-slate-500">
                    MahaRERA {row.regno}{row.registrations && row.registrations > 1 ? ` + ${row.registrations - 1} more` : ''}
                  </p>
                </li>
              ))}
            </ul>
          </section>
        )}

        {schools && schools.schools.length > 0 && (
          <section aria-labelledby="schools-title" className={card}>
            <h2 id="schools-title" className="text-xl font-bold">Schools near Upper Kharadi</h2>
            <ul className="mt-3 list-none divide-y divide-slate-100 p-0">
              {schools.schools.map((s) => (
                <li key={s.name} className="flex justify-between gap-3 py-2">
                  <span>{s.name}<span className="block text-sm text-slate-600">{[s.board, s.level].filter(Boolean).join(' · ')}</span></span>
                  <span className="whitespace-nowrap font-semibold">{s.km} km</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-slate-600">
              Straight-line distances from the middle of Upper Kharadi. Source: {schools.sources.map((s) => s.name).join(', ')}.
            </p>
          </section>
        )}

        {commute && commute.rows.length > 0 && (
          <section aria-labelledby="roads-title" className={card}>
            <h2 id="roads-title" className="text-xl font-bold">By road from Upper Kharadi</h2>
            <ul className="mt-3 list-none divide-y divide-slate-100 p-0">
              {commute.rows.map((r) => (
                <li key={r.hub} className="py-2">
                  <p className="font-semibold">{r.hub}</p>
                  <p className="text-sm text-slate-600">{r.km} km · {minutes(r.am)} at 9 am · {minutes(r.pm)} back at 6 pm</p>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-slate-600">
              Weekday drive times with typical traffic from the middle of Upper Kharadi, {commute.sources.map((s) => s.name).join(', ')},
              read {longDay(commute.updated)}.
            </p>
          </section>
        )}
      </div>

      <footer className="border-t border-slate-200 bg-white px-4 py-8 text-sm text-slate-600">
        <div className="mx-auto max-w-3xl space-y-2">
          <p>Run by Avasetu. Not the website of Godrej Properties. Project and company names belong to their owners.</p>
          <p>
            Check any project at{' '}
            <a href="https://maharera.maharashtra.gov.in" className="underline">maharera.maharashtra.gov.in</a>.
          </p>
          <p><a href="/privacy" className="underline">Privacy</a></p>
        </div>
      </footer>
    </div>
  )
}
