import React from 'react'
import TrackedLink from './TrackedLink'
import { chatWhatsAppUrl } from '@/lib/site/links'

const HOUSE_AGENT = process.env.NEXT_PUBLIC_DEFAULT_AGENT_SLUG || 'avasetu'

/** The one ask on /compare and /shortlist (ranked plan of 2 Jan 2027, idea 7: a buyer who had narrowed the choice could only
 *  send it to someone else). It asks for prices only, and names the projects in words the bot reads. */
export default function AskTheseButton({ names, url }: { names: string[]; url: string }) {
  const chat = chatWhatsAppUrl()
  if (!chat || !names.length) return null
  const what = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  return (
    <TrackedLink href={`${chat}?text=${encodeURIComponent(`Hi Avasetu, please send me prices of ${what}. ${url}`)}`}
      event="whatsapp_click" agentSlug={HOUSE_AGENT} target="_blank" rel="noopener noreferrer" data-testid="ask-these"
      className="inline-flex min-h-[48px] items-center justify-center rounded-xl bg-[#25D366] px-5 font-extrabold text-[#053b1a] no-underline">
      Ask us for prices<span className="sr-only"> (opens WhatsApp)</span>
    </TrackedLink>
  )
}
