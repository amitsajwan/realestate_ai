import React from 'react'
import { projectAsks } from '@/lib/site/strings'
import TrackedLink from '@/components/site/TrackedLink'

/**
 * The ask placed where a buyer has just read the facts (possession, homes booked), so they need not scroll past every section to
 * the form at the end. It jumps to the page's enquiry form (`#enquire`) under the page's one action label; WhatsApp is the second
 * action and shows only when the page has a number for it.
 * `compact` is the desktop version at the top of the sticky side column.
 */
export default function AskPrompt({ name, note, whatsappUrl, compact = false, plans = false, label = projectAsks(plans).full, siteVisitHref, agentSlug = 'avasetu', projectId }: {
  /** the "who calls you back" line; a page with its enquiry form below leaves it to the form, so it is said once */
  name: string; note?: string; whatsappUrl?: string | null; compact?: boolean
  /** the page shows a floor plan: only then do the words offer one (lib/site/strings projectAsks) */
  plans?: boolean
  /** the page's one action label, when it words it its own way (the register page's PROJECT_CTA.today) */
  label?: string
  /** Project-page desktop card: the same two explicit actions as the phone bar. */
  siteVisitHref?: string; agentSlug?: string; projectId?: string
}) {
  return (
    <section aria-label={`Ask about ${name}`} data-print="hide" data-testid={compact ? 'ask-prompt-side' : 'ask-prompt'}
      className={'rounded-2xl border border-amber-200 bg-amber-50 ' + (compact ? 'p-4' : 'p-4 sm:p-5')}>
      <p className={'font-bold text-slate-900 ' + (compact ? 'text-base' : 'text-lg')}>{siteVisitHref ? projectAsks(plans).cardTitle : 'Planning to buy here?'}</p>
      {!compact && <p className="mt-1 text-sm text-slate-700">Ask about prices,{plans ? ' floor plans,' : ''} offers or a site visit.{note ? ` ${note}` : ''}</p>}
      {siteVisitHref ? <div className="mt-3 flex flex-col gap-2">
        {whatsappUrl && <TrackedLink href={whatsappUrl} target="_blank" rel="noopener noreferrer" event="whatsapp_price_sheet" agentSlug={agentSlug} listingId={projectId}
          className="inline-flex min-h-[48px] items-center justify-center rounded-xl bg-[#25d366] px-4 text-center text-sm font-bold text-[#053b1a] no-underline">{projectAsks(plans).cardWhatsApp}</TrackedLink>}
        {whatsappUrl && <p className="text-center text-xs text-slate-600">Opens WhatsApp. We reply there, and call only if you ask.</p>}
        <TrackedLink href={siteVisitHref} event="site_visit" agentSlug={agentSlug} listingId={projectId}
          className="inline-flex min-h-[44px] items-center justify-center font-semibold text-[#13213f] underline underline-offset-2">Book a site visit</TrackedLink>
      </div> : <div className={'mt-3 flex gap-2 ' + (compact ? 'flex-col' : 'flex-wrap')}>
        <a href="#enquire" className="inline-flex min-h-[48px] items-center justify-center rounded-full bg-[#0f2340] px-6 font-bold text-white no-underline">
          {label}
        </a>
        {whatsappUrl && (
          <a href={whatsappUrl} target="_blank" rel="noopener noreferrer"
            className="inline-flex min-h-[48px] items-center justify-center rounded-full bg-[#25D366] px-6 font-bold text-[#053b1a] no-underline">
            WhatsApp<span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </div>}
    </section>
  )
}
