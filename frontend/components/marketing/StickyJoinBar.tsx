'use client'

import React, { useEffect, useState } from 'react'
import { trackEvent } from '@/lib/site/tracking'
import CallbackButton from '@/components/site/CallbackButton'

/**
 * Phone-only bar with the join button (and WhatsApp when configured). It shows once the hero buttons (`watchId`) have scrolled
 * away and hides again while the invite form (`formId`) is on screen, so it never covers the form or the keyboard.
 * `whatsappFirst`: WhatsApp is the wide main button and the form the small one.
 * `whatsappOnly`: one full-width green WhatsApp button, shown from the first screen on (Avasetu's project pages, where almost every
 * lead comes by WhatsApp, 2026-12-05); still hidden while the form is on screen. A plain wa.me link, so GA4's whatsapp_click
 * counts it as it does the others. The bar is fixed and slides in, so it moves nothing on the page.
 */
export default function StickyJoinBar({ watchId, formId, label, whatsappUrl, whatsappLabel, href, whatsappFirst = false, secondaryHref, secondaryLabel, whatsappOnly = false,
  projectActions = false, agentSlug = 'avasetu', projectId, callUrl = null, similarUrl = null, similarLabel = 'Similar homes', callbackTopic, agentName, askLabel = 'Price sheet on WhatsApp' }: {
  watchId: string; formId: string; label: string; whatsappUrl?: string | null; whatsappLabel: string; href?: string; whatsappFirst?: boolean
  secondaryHref?: string; secondaryLabel?: string; whatsappOnly?: boolean
  /** The project page's asks (WhatsApp, Call, Visit); kept separate in analytics and hidden for MahaRERA warnings by the caller. */
  projectActions?: boolean; agentSlug?: string; projectId?: string
  /** with projectActions: the Call button's tel link (none without one), and a nearly sold-out page's similar-homes ask */
  callUrl?: string | null; similarUrl?: string | null; similarLabel?: string
  /** with projectActions and no callUrl: what a call-back request is about; the bar's Call back opens that request's form */
  callbackTopic?: string; agentName?: string
  /** with projectActions: the WhatsApp button's words, which follow what the page holds (lib/site/strings projectAsks) */
  askLabel?: string
}) {
  const [heroGone, setHeroGone] = useState(false)
  const [formSeen, setFormSeen] = useState(false)
  const [callback, setCallback] = useState(false)

  useEffect(() => {
    const hero = document.getElementById(watchId)
    const form = document.getElementById(formId)
    if (!hero || !form || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.target === hero) setHeroGone(!e.isIntersecting && e.boundingClientRect.top < 0)
        if (e.target === form) setFormSeen(e.isIntersecting)
      }
    })
    io.observe(hero)
    io.observe(form)
    return () => io.disconnect()
  }, [watchId, formId])

  const single = whatsappOnly && !!whatsappUrl
  // a project page's WhatsApp tap is reported with the project (backend tracking/taps.py joins it to the WhatsApp lead it
  // starts); a bar on a page with no project (the agents' page) reports nothing
  const tap = () => { if (projectId) trackEvent('whatsapp_click', agentSlug, projectId) }
  const show = (single || projectActions || heroGone) && !formSeen
  // the owner's Call is a call back (2026-12-18: "its call back"): with no number to ring, the bar's Call back opens the call-back
  // request in a panel above the bar, and the tap is reported as a call_click with the project
  const callBack = callbackTopic ? (
    <button type="button" tabIndex={show ? 0 : -1} data-testid="sticky-callback" aria-expanded={callback}
      onClick={() => { if (!callback) trackEvent('call_click', agentSlug, projectId); setCallback(!callback) }}
      className="flex min-h-[56px] flex-1 items-center justify-center rounded-xl border-2 border-[#13213f] px-2 text-sm font-bold text-[#13213f]">
      Call back
    </button>
  ) : null
  const chatFirst = whatsappFirst && !!whatsappUrl
  return (
    <div data-print="hide" aria-hidden={!show} data-testid="sticky-join"
      className={'fixed inset-x-0 bottom-0 z-30 border-t px-3 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] transition-transform duration-200 md:hidden '
        + (projectActions ? 'border-slate-200 bg-white shadow-[0_-4px_16px_rgba(15,35,64,0.10)] ' : 'border-white/10 bg-[#0f2340] px-4 ')
        + (show ? 'translate-y-0' : 'pointer-events-none translate-y-full')}>
      {projectActions && callback && callbackTopic && (
        <div className="absolute inset-x-0 bottom-full rounded-t-2xl border-t border-slate-200 bg-white p-3 shadow-[0_-4px_16px_rgba(15,35,64,0.10)]" data-testid="sticky-callback-panel">
          <div className="flex items-start justify-between gap-2">
            <CallbackButton topic={callbackTopic} agentSlug={agentSlug} agentName={agentName} startOpen />
            <button type="button" onClick={() => setCallback(false)} aria-label="Close" className="min-h-[44px] min-w-[44px] text-xl text-slate-500">×</button>
          </div>
        </div>
      )}
      {projectActions ? (
        // the contact redesign (owner approved 2026-12-18): this project's WhatsApp ask takes about half the bar, then Call once
        // a number is set, then Visit; a nearly sold-out page asks about this project and offers similar homes beside it. Every
        // button reports its tap with the project.
        <div className="flex gap-2">
          <a href={whatsappUrl ?? '#'} target={whatsappUrl ? '_blank' : undefined} rel={whatsappUrl ? 'noopener noreferrer' : undefined}
            aria-disabled={!whatsappUrl} tabIndex={show && whatsappUrl ? 0 : -1} onClick={(e) => {
              if (!whatsappUrl) { e.preventDefault(); return }
              trackEvent(similarUrl ? 'whatsapp_click' : 'whatsapp_price_sheet', agentSlug, projectId)
            }} data-testid="sticky-whatsapp-price-sheet" data-placement="sticky"
            className={(similarUrl ? 'flex-1 ' : 'w-1/2 ') + 'flex min-h-[56px] items-center justify-center rounded-xl bg-[#25d366] px-2 text-center text-sm font-extrabold leading-tight text-[#053b1a] no-underline'}>
            {similarUrl ? 'Ask about this project' : askLabel}
          </a>
          {similarUrl ? (
            <>
            {callUrl ? null : callBack}
            <a href={similarUrl} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1} data-testid="sticky-similar"
              onClick={() => trackEvent('whatsapp_click', agentSlug, projectId)}
              className="flex min-h-[56px] flex-1 items-center justify-center rounded-xl border-2 border-[#13213f] px-2 text-center text-sm font-bold text-[#13213f] no-underline">
              {similarLabel}
            </a>
            </>
          ) : (
            <>
              {callUrl ? (
                <a href={callUrl} tabIndex={show ? 0 : -1} data-testid="sticky-call" onClick={() => trackEvent('call_click', agentSlug, projectId)}
                  className="flex min-h-[56px] flex-1 items-center justify-center rounded-xl border-2 border-[#13213f] px-2 text-sm font-bold text-[#13213f] no-underline">
                  Call
                </a>
              ) : callBack}
              <a href="#visit" tabIndex={show ? 0 : -1} data-testid="sticky-visit" onClick={() => trackEvent('site_visit', agentSlug, projectId)}
                className="flex min-h-[56px] flex-1 items-center justify-center rounded-xl border-2 border-[#13213f] px-2 text-sm font-bold text-[#13213f] no-underline">
                Visit
              </a>
            </>
          )}
        </div>
      ) : single ? (
        <a href={whatsappUrl!} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1} onClick={tap} data-testid="sticky-whatsapp" data-placement="sticky"
          className="flex h-14 w-full items-center justify-center rounded-xl bg-[#25D366] px-4 text-lg font-extrabold text-[#053b1a] no-underline">
          {whatsappLabel}<span className="sr-only"> (opens WhatsApp)</span>
        </a>
      ) : secondaryHref && secondaryLabel ? (
        <div className="flex gap-2">
          <a href={href ?? '#' + formId} tabIndex={show ? 0 : -1}
            className="flex min-h-[48px] flex-1 items-center justify-center rounded-xl bg-[#f0b440] px-3 text-sm font-extrabold text-[#0f2340] no-underline">
            {label}
          </a>
          <a href={secondaryHref} tabIndex={show ? 0 : -1}
            className="flex min-h-[48px] flex-1 items-center justify-center rounded-xl border-2 border-white/70 px-3 text-sm font-bold text-white no-underline">
            {secondaryLabel}
          </a>
        </div>
      ) : chatFirst ? (
        <div className="flex gap-2">
          <a href={whatsappUrl!} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1} onClick={tap} data-testid="sticky-whatsapp"
            className="flex min-h-[48px] flex-1 items-center justify-center rounded-xl bg-[#25D366] px-4 text-base font-extrabold text-[#053b1a] no-underline">
            {whatsappLabel}<span className="sr-only"> (opens WhatsApp)</span>
          </a>
          <a href={href ?? '#' + formId} tabIndex={show ? 0 : -1}
            className="flex min-h-[48px] items-center justify-center rounded-xl border-2 border-white/70 px-4 font-bold text-white no-underline">
            Form
          </a>
        </div>
      ) : (
      <div className="flex gap-2">
        <a href={href ?? '#' + formId} tabIndex={show ? 0 : -1}
          className="flex min-h-[48px] flex-1 items-center justify-center rounded-xl bg-[#f0b440] px-4 text-base font-extrabold text-[#0f2340] no-underline">
          {label}
        </a>
        {whatsappUrl && (
          <a href={whatsappUrl} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1} onClick={tap}
            className="flex min-h-[48px] items-center justify-center rounded-xl border-2 border-white/70 px-4 font-bold text-white no-underline">
            {whatsappLabel}<span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </div>
      )}
    </div>
  )
}
