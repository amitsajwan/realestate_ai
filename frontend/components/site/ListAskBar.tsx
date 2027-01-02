'use client'

import React, { useEffect, useState } from 'react'
import TrackedLink from './TrackedLink'

const HOUSE_AGENT = process.env.NEXT_PUBLIC_DEFAULT_AGENT_SLUG || 'avasetu'

/** A field the keyboard opens for: a tick box or a button is not one. */
const typesInto = (el: EventTarget | null) =>
  el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && !['checkbox', 'radio', 'submit', 'button'].includes(el.type))

/** The one WhatsApp ask fixed at the bottom of a size or budget list on a phone (the ranked plan of 2 Jan 2027, idea 1: a long list
 *  left the buyer no way to ask without choosing a project first). It is there from the first screen, says only what the list holds,
 *  and steps aside while the buyer types in a card's "Call me back" box. The tap is counted with the page it was made on. */
export default function ListAskBar({ href, label }: { href: string; label: string }) {
  const [typing, setTyping] = useState(false)
  useEffect(() => {
    const on = (e: FocusEvent) => { if (typesInto(e.target)) setTyping(true) }
    const off = (e: FocusEvent) => { if (typesInto(e.target)) setTyping(false) }
    document.addEventListener('focusin', on)
    document.addEventListener('focusout', off)
    return () => { document.removeEventListener('focusin', on); document.removeEventListener('focusout', off) }
  }, [])
  return (
    <div data-print="hide" data-testid="list-ask-bar"
      className={(typing ? 'hidden ' : '') + 'fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white px-3 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] shadow-[0_-4px_16px_rgba(15,35,64,0.10)] md:hidden'}>
      <TrackedLink href={href} event="whatsapp_click" agentSlug={HOUSE_AGENT} target="_blank" rel="noopener noreferrer" data-placement="sticky"
        className="flex min-h-[56px] w-full items-center justify-center rounded-xl bg-[#25D366] px-4 text-center text-base font-extrabold leading-tight text-[#053b1a] no-underline">
        {label}<span className="sr-only"> (opens WhatsApp)</span>
      </TrackedLink>
    </div>
  )
}
