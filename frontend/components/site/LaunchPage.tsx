import React from 'react'
import EnquiryForm, { type EnquiryChoice } from '@/components/site/EnquiryForm'
import TrackingBeacon from '@/components/site/TrackingBeacon'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { homesOf, longDay, possessionOf, type RegisterProject } from '@/lib/site/register'
import type { Launch } from '@/lib/site/launch'

/** A launch domain's one page. Everything it says about the project comes from the registration (`project`); without one
 *  (a local preview) each such line says it is waiting for MahaRERA, never a guess. */
export default function LaunchPage({ launch, project, whatsappDigits, siteUrl }: {
  launch: Launch; project: RegisterProject | null; whatsappDigits: string | null; siteUrl: string
}) {
  const name = project ? project.marketed_name || project.name : launch.name
  const facts = registrationFacts(project)
  const topic = `${name} (launch page)`
  const choices: EnquiryChoice[] = [
    { label: 'Price sheet', anchor: 'enquire', title: 'Get the price sheet and floor plans', topic: `${topic}: price sheet`,
      waMessage: `Hi, please send the price sheet for ${name}.`, submitLabel: 'Send me the price sheet' },
    { label: 'Site visit', anchor: 'visit', title: 'Book a site visit', topic: `${topic}: site visit`,
      waMessage: `Hi, I would like to visit ${name}.`, submitLabel: 'Ask for a visit' },
  ]
  const { agent } = launch
  return (
    // data-surface="v2": as the other public pages, so the old phone styles do not repaint headings and buttons
    <div data-surface="v2" className="bg-[#f7f4ee] text-slate-900" style={AVASETU_SITE_VARS}>
      <TrackingBeacon agentSlug={agent.slug} />
      {!project && (
        <p role="status" className="bg-[#f0b440] px-4 py-2 text-center text-sm font-semibold text-[#0f2340]">
          Preview, not published. This page goes live only after MahaRERA registers the project.
        </p>
      )}
      <p className="bg-white px-4 py-2 text-center text-sm text-slate-700">
        {agent.name}, MahaRERA-registered agent {agent.reraNo}, with Avasetu. This is not Godrej Properties&apos; website.
      </p>

      <header className="bg-[#0f2340] px-4 pb-16 pt-10 text-white sm:pb-20 sm:pt-16">
        <div className="mx-auto max-w-5xl">
          <p className="text-sm font-semibold uppercase tracking-widest text-[#f0b440]">Kharadi-Wagholi, Pune</p>
          <h1 className="mt-2 max-w-2xl text-3xl font-bold leading-tight tracking-tight sm:text-5xl">{name}</h1>
          <p className="mt-3 max-w-xl text-lg text-slate-200">
            Ask for the price sheet or a site visit, and check the registration yourself before you pay anything.
          </p>
          <p className="mt-3 text-sm text-slate-300">
            MahaRERA registration: <span className="font-semibold text-white">{project ? project.regno : 'awaited'}</span>
          </p>
          <div className="mt-6 flex flex-wrap gap-3">
            <a href="#enquire" className="inline-flex min-h-[48px] items-center rounded-xl bg-[#f0b440] px-6 font-bold text-[#0f2340] no-underline">
              Get the price sheet
            </a>
            <a href="#visit" className="inline-flex min-h-[48px] items-center rounded-xl border border-white/60 px-6 font-semibold text-white no-underline">
              Book a site visit
            </a>
          </div>
        </div>
      </header>

      <div className="mx-auto -mt-8 grid max-w-5xl gap-6 px-4 pb-12 lg:grid-cols-[1fr_24rem] lg:items-start">
        <div className="space-y-6">
          <section aria-labelledby="facts-title" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 id="facts-title" className="text-xl font-bold">What MahaRERA says</h2>
            <dl className="mt-3 divide-y divide-slate-100">
              {facts.map(([label, value]) => (
                <div key={label} className="flex flex-wrap justify-between gap-x-4 py-2">
                  <dt className="text-slate-600">{label}</dt>
                  <dd className="font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
            {project?.maharera_url && (
              <a href={project.maharera_url} target="_blank" rel="noopener noreferrer" className="mt-3 inline-block font-semibold text-[#0f2340] underline">
                Open the MahaRERA record<span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
          </section>

          {launch.land && (
            <section aria-labelledby="land-title" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 id="land-title" className="text-xl font-bold">The land</h2>
              <p className="mt-2 text-slate-700">{launch.land}</p>
            </section>
          )}

          <section aria-labelledby="check-title" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 id="check-title" className="text-xl font-bold">Check these before you book</h2>
            <ul className="mt-3 list-disc space-y-2 pl-5 text-slate-700">
              <li>Compare prices by carpet area, the floor space inside your walls, not by built-up or saleable area.</li>
              <li>Ask for the total: base price, GST, stamp duty, registration, parking and every other charge.</li>
              <li>Take the possession date from MahaRERA and see that your agreement says the same.</li>
              <li>Pay only into the project&apos;s account, against a receipt, and register the agreement before paying over 10%.</li>
              <li>Read which tower and floor you are buying, and that tower&apos;s own dates.</li>
            </ul>
          </section>
        </div>

        <div className="lg:sticky lg:top-4">
          <EnquiryForm agentSlug={agent.slug} agentName={agent.name} agentPhone={whatsappDigits} topic={topic}
            waMessage={`Hi, I am interested in ${name}.`} choices={choices} />
        </div>
      </div>

      <footer className="border-t border-slate-200 bg-white px-4 py-8 text-sm text-slate-600">
        <div className="mx-auto max-w-5xl space-y-2">
          <p>
            Marketed by {agent.name}, a registered real estate agent (MahaRERA {agent.reraNo}), with Avasetu. Not the website of
            Godrej Properties. Project and company names belong to their owners.
          </p>
          <p>
            Check any project and agent at{' '}
            <a href="https://maharera.maharashtra.gov.in" className="underline">maharera.maharashtra.gov.in</a>.
          </p>
          <p className="flex flex-wrap gap-4">
            <a href="/privacy" className="underline">Privacy</a>
            <a href="/terms" className="underline">Terms</a>
            <a href={`${siteUrl}/pune/upper-kharadi`} className="underline">Other registered projects in Upper Kharadi</a>
          </p>
        </div>
      </footer>
    </div>
  )
}

/** The registration's lines, from the same helpers the project pages use (a project in several registrations says the whole). */
export function registrationFacts(p: RegisterProject | null): [string, string][] {
  const waiting = 'Shown once registered'
  if (!p) return [['Registration number', waiting], ['Possession date filed', waiting], ['Homes', waiting], ['Builder on record', waiting]]
  const when = possessionOf(p)
  const homes = homesOf(p)
  const filed = when.date ? longDay(when.date) : when.from && when.to ? `${longDay(when.from)} to ${longDay(when.to)}` : ''
  const rows: [string, string][] = [['Registration number', p.regno]]
  if (filed) rows.push(['Possession date filed', filed])
  if (homes.total) rows.push(['Homes', homes.total.toLocaleString('en-IN') + (homes.across ? ` (${homes.across})` : '')])
  if (p.promoter) rows.push(['Builder on record', p.promoter])
  return rows
}
