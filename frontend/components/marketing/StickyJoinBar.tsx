'use client'

import React, { useEffect, useState } from 'react'

/**
 * Phone-only bar with the join button (and WhatsApp when configured). It shows once the hero buttons (`watchId`) have scrolled
 * away and hides again while the invite form (`formId`) is on screen, so it never covers the form or the keyboard.
 * `whatsappFirst`: WhatsApp is the wide main button and the form the small one.
 * `whatsappOnly`: one full-width green WhatsApp button, shown from the first screen on (Avasetu's project pages, where almost every
 * lead comes by WhatsApp, 2026-12-05); still hidden while the form is on screen. A plain wa.me link, so GA4's whatsapp_click
 * counts it as it does the others. The bar is fixed and slides in, so it moves nothing on the page.
 */
export default function StickyJoinBar({ watchId, formId, label, whatsappUrl, whatsappLabel, href, whatsappFirst = false, secondaryHref, secondaryLabel, whatsappOnly = false }: {
  watchId: string; formId: string; label: string; whatsappUrl?: string | null; whatsappLabel: string; href?: string; whatsappFirst?: boolean
  secondaryHref?: string; secondaryLabel?: string; whatsappOnly?: boolean
}) {
  const [heroGone, setHeroGone] = useState(false)
  const [formSeen, setFormSeen] = useState(false)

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
  const show = (single || heroGone) && !formSeen
  const chatFirst = whatsappFirst && !!whatsappUrl
  return (
    <div data-print="hide" aria-hidden={!show} data-testid="sticky-join"
      className={'fixed inset-x-0 bottom-0 z-30 border-t border-white/10 bg-[#0f2340] px-4 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] transition-transform duration-200 md:hidden '
        + (show ? 'translate-y-0' : 'pointer-events-none translate-y-full')}>
      {single ? (
        <a href={whatsappUrl!} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1} data-testid="sticky-whatsapp" data-placement="sticky"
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
          <a href={whatsappUrl!} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1} data-testid="sticky-whatsapp"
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
          <a href={whatsappUrl} target="_blank" rel="noopener noreferrer" tabIndex={show ? 0 : -1}
            className="flex min-h-[48px] items-center justify-center rounded-xl border-2 border-white/70 px-4 font-bold text-white no-underline">
            {whatsappLabel}<span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </div>
      )}
    </div>
  )
}
