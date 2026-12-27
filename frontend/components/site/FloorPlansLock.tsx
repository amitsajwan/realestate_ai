'use client'

import React, { useEffect, useState } from 'react'
import { normalizeIndianMobile } from '@/lib/site/phone'
import { whatsappLink } from '@/lib/site/links'
import { submitInquiry } from '@/lib/site/tracking'
import type { ProfilePicture } from '@/lib/site/profile'
import { Credit, Picture } from '@/components/site/ProfilePictures'
import { contactName, contactNameStart } from '@/lib/site/strings'
import { DrawingCard, type Drawing } from '@/components/site/Plans3D'
import { numberPromise } from '@/lib/site/promise'

/** Who a floor-plan request goes to: the same agent as the page's enquiry form. */
export interface PlansLead {
  agentSlug: string
  agentName: string
  agentPhone?: string | null
  /** what the request is about, e.g. "Godrej Ivara (MahaRERA PR...)" */
  topic: string
  waMessage: string
  /** our project sheet (backend areastats/projectsheet.py), offered when we hold no builder's brochure */
  sheet?: string
}

const KEY = 'avasetu-plans-open'

function opened(topic: string): boolean {
  try {
    return (JSON.parse(localStorage.getItem(KEY) || '[]') as string[]).includes(topic)
  } catch {
    return false
  }
}

function remember(topic: string) {
  try {
    const seen = JSON.parse(localStorage.getItem(KEY) || '[]') as string[]
    localStorage.setItem(KEY, JSON.stringify([...seen.filter((t) => t !== topic), topic].slice(-50)))
  } catch {
    /* private window: the plans stay open for this visit only */
  }
}

/** A plan drawn in lines, blurred behind the form when we have no plan of the project yet: it shows what the form gives. */
function Sketch() {
  return (
    <svg viewBox="0 0 320 200" aria-hidden className="h-full w-full text-slate-400">
      <g fill="none" stroke="currentColor" strokeWidth="3">
        <rect x="10" y="10" width="300" height="180" />
        <path d="M130 10v110M10 120h190M200 70v120M200 70h110M250 70v60M250 130h60M60 120v70" />
      </g>
    </svg>
  )
}

/** Floor plans behind a short form (owner 2026-10-22): name, mobile and consent make a lead for the page's agent ("Floor plans
 * of ..."), then the plans we keep are shown; without any, the agent sends them on WhatsApp. Opened once per browser. Our 3D
 * drawings of the checked plans (`drawn`, backend areastats/plans3d.py) take the plans' place when there are any (owner
 * 2026-10-31: "once we get their enquiry or contact details, just show them our modified original"). */
/** The builder's brochure, once the form is sent: a plain link to our copy (backend profile.brochure_file). */
function BrochureLink({ brochure, name }: { brochure: { url: string; pages: number }; name: string }) {
  return (
    <a href={brochure.url} target="_blank" rel="noopener nofollow" data-testid="brochure-download"
      className="mt-4 inline-flex min-h-[48px] items-center justify-center rounded-xl border-2 border-[var(--site-primary,#0f2340)] px-5 font-bold text-[var(--site-primary,#0f2340)] no-underline">
      Download the {name} brochure (PDF{brochure.pages ? `, ${brochure.pages} pages` : ''})
    </a>
  )
}

/** Our project sheet when there is no builder's brochure and we hold the builder's plans (owner: "without floor plans sheet
 *  makes no sense") (owner 2026-12-11: "we create floor plans and PDF out of them"): what
 *  the page says, in one file a buyer can keep, named as ours. */
function SheetLink({ url, name }: { url: string; name: string }) {
  return (
    <a href={url} target="_blank" rel="noopener nofollow" data-testid="sheet-download"
      className="mt-4 inline-flex min-h-[48px] items-center justify-center rounded-xl border-2 border-[var(--site-primary,#0f2340)] px-5 font-bold text-[var(--site-primary,#0f2340)] no-underline">
      Download our {name} project sheet (PDF)
    </a>
  )
}

/** Floor plans and, when we hold one, the builder's brochure behind one form (owner 2026-12-11: "download button should get us
 *  the number"): the same lead, its message naming both. */
export default function FloorPlansLock({ plans, drawn = [], name, lead, brochure = null }: {
  plans: ProfilePicture[]; drawn?: Drawing[]; name: string; lead: PlansLead; brochure?: { url: string; pages: number } | null
}) {
  const [open, setOpen] = useState(false)
  const [who, setWho] = useState('')
  const [phone, setPhone] = useState('')
  const [consent, setConsent] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => setOpen(opened(lead.topic)), [lead.topic])

  const onSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    const n = normalizeIndianMobile(phone)
    if (who.trim().length < 2) return setError('Please enter your name')
    if (!n) return setError('Enter a valid 10-digit Indian mobile number (starts with 6-9)')
    if (!consent) return setError('Please tick the box so ' + contactName(lead.agentName) + ' can send you the plans')
    setBusy(true)
    const ok = await submitInquiry(lead.agentSlug, undefined, {
      name: who.trim(), phone: n, consent, message: `${brochure ? 'Floor plans and brochure' : 'Floor plans'} of ${lead.topic}`,
    })
    setBusy(false)
    if (!ok) return setError('Could not send. Please try again or use WhatsApp.')
    remember(lead.topic)
    setOpen(true)
  }

  const wa = whatsappLink(lead.agentPhone, `${lead.waMessage} Please send the floor plans.`)
  const field = 'mt-1 block min-h-[48px] w-full rounded-lg border border-slate-300 bg-white px-3 text-base text-slate-900 placeholder:text-slate-400'
  return (
    <section aria-labelledby="plans-title" data-testid="plans" id="floor-plans" className="scroll-mt-20">
      <h2 id="plans-title" className="text-xl font-bold">{brochure ? 'Floor plans and brochure' : 'Floor plans'}</h2>
      {open ? (
        drawn.length > 0 ? (
          <>
            <div className="mt-3 space-y-6">{drawn.map((i) => <DrawingCard key={i.url} i={i} name={name} />)}</div>
            <p className="mt-2 text-sm text-slate-700">{contactNameStart(lead.agentName)} will also send you the builder&apos;s plan sheet of the flat you choose.</p>
          </>
        ) : plans.length > 0 ? (
          <>
            {/* One plan per row at its own shape: builders' plan sheets are mostly white margin, and two to a row left the
                rooms and the legend too small to read (owner 2026-11-01: "if we don't have images, just enlarge"). */}
            <div className="mt-3 space-y-4">
              {plans.map((p) => (
                <figure key={p.url}>
                  <div className="[&_img]:h-auto [&_img]:bg-white [&_img]:object-contain"><Picture pic={p} fallback={`${name} – floor plan`} /></div>
                  <figcaption className="mt-1 text-sm text-slate-700">{p.alt || `${name} floor plan`}</figcaption>
                  {p.found_at && <p className="text-xs text-slate-500">Source checked {new Date(`${p.found_at}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}{p.site ? ` · ${p.site}` : ''}</p>}
                </figure>
              ))}
            </div>
            <Credit pics={plans} name={name} />
            <p className="mt-2 text-sm text-slate-700">{contactNameStart(lead.agentName)} will also send you the plans of the flat you choose.</p>
          </>
        ) : (
          <div aria-live="polite" className="mt-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4">
            <p className="font-semibold text-emerald-900">Thank you. {contactNameStart(lead.agentName)} will send you the floor plans of {name} on WhatsApp.</p>
            {wa && (
              <a href={wa} target="_blank" rel="noopener noreferrer"
                className="mt-3 inline-flex min-h-[48px] items-center justify-center rounded-xl bg-[#25D366] px-6 font-bold text-[#053b1a] no-underline">
                Ask on WhatsApp now
              </a>
            )}
          </div>
        )
      ) : (
        <div className="relative mt-3 overflow-hidden rounded-2xl border border-slate-200 bg-white px-4 py-6">
          <div aria-hidden className="pointer-events-none absolute inset-0 grid select-none grid-cols-2 content-start gap-2 p-3 blur-md">
            {drawn.length > 0
              // eslint-disable-next-line @next/next/no-img-element
              ? drawn.slice(0, 6).map((i) => <img key={i.url} src={i.url} alt={`${name} 3D floor plan, preview`} className="aspect-[16/9] w-full object-cover" />)
              : plans.length > 0
              // zoomed past the sheet's white margin, so the blur shows rooms rather than specks
              ? plans.slice(0, 6).map((p) => (
                <div key={p.url} className="aspect-[16/10] overflow-hidden bg-white">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={p.url} alt={p.alt ? `${p.alt}, preview` : `${name} floor plan, preview`} className="h-full w-full scale-150 object-contain" />
                </div>
              ))
              : [0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="aspect-[16/10]"><Sketch /></div>)}
          </div>
          <form onSubmit={onSubmit} noValidate
            className="relative mx-auto max-w-sm space-y-3 rounded-2xl bg-white/95 p-4 shadow-lg">
            <p className="font-semibold text-slate-900">
              {drawn.length > 0 ? `See ${drawn.length > 1 ? `the ${drawn.length} homes` : 'the home'} in 3D, with room sizes`
                : plans.length > 0 ? `See the ${plans.length} floor plan${plans.length > 1 ? 's' : ''}${brochure ? ' and download the brochure' : ''}`
                : brochure ? 'Download the builder\'s brochure' : 'We send them to you on WhatsApp'}
            </p>
            <label className="block text-sm font-medium">Your name
              <input name="name" autoComplete="name" value={who} onChange={(e) => setWho(e.target.value)} className={field} />
            </label>
            <label className="block text-sm font-medium">Mobile number
              <input name="phone" type="tel" inputMode="tel" autoComplete="tel" placeholder="10-digit number" value={phone}
                onChange={(e) => setPhone(e.target.value)} className={field} />
            </label>
            <p className="text-sm text-slate-600">{numberPromise(contactNameStart(lead.agentName))}</p>
            <label className="flex min-h-[44px] items-start gap-3">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1 h-6 w-6 flex-none" />
              <span className="text-sm">I agree to be contacted by {contactName(lead.agentName)} about this project.</span>
            </label>
            {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
            <button type="submit" disabled={busy}
              className="min-h-[48px] w-full rounded-xl bg-[var(--site-primary,#0f2340)] px-4 font-bold text-[var(--site-on-primary,#fff)] disabled:opacity-60">
              {busy ? 'Sending...' : drawn.length > 0 || plans.length > 0 ? 'Show the floor plans' : brochure ? 'Get the brochure' : 'Get the floor plans'}
            </button>
          </form>
        </div>
      )}
      {open && brochure && <BrochureLink brochure={brochure} name={name} />}
      {open && !brochure && lead.sheet && plans.length > 0 && <SheetLink url={lead.sheet} name={name} />}
    </section>
  )
}
