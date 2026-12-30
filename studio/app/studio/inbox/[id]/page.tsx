'use client'
import Link from 'next/link'
import { useParams, useRouter } from 'next/navigation'
import React from 'react'
import { ChatLog } from '@/components/app/ChatBubble'
import { Btn, ErrorBox, PageTitle, Spinner } from '@/components/app/ui'
import { ApprovedMessage } from '@/components/app/ApprovedMessage'
import { ReplyBox } from '@/components/app/ReplyBox'
import { api, errorMessage } from '@/lib/app/client'
import { BRAND_NAME } from '@shared/brand'
import { timeAgo } from '@/lib/app/format'
import { PassBox, PassedNote } from '@/components/app/PassBox'
import { CHANNEL_CHIP, CHANNEL_LABEL, inboxApi, isComment, type InboxThreadFull, type PassResult } from '@/lib/app/inbox'

/**
 * A chat whose buyer has a lead opens the lead over the Inbox, where the chat is one of its tabs (docs/plan/agent-teams.md). Only when
 * that page can really show it: the lead opens for this person, is still theirs to work, and lists this chat. An agent's chat, a
 * comment and a chat passed to someone else stay here.
 */
async function leadPageOf(doc: InboxThreadFull): Promise<string | null> {
  if (!doc.lead_id || doc.role === 'agent' || isComment(doc.channel) || doc.passed === 'out') return null
  try {
    const [lead, chats] = await Promise.all([api.getLead(doc.lead_id), inboxApi.forLead(doc.lead_id)])
    if (lead.passed_to || !chats.some((c) => c.id === doc.id)) return null
    // over the Inbox list, so closing it is back on the Inbox (lib/app/leadPop.ts)
    return `/studio/inbox?lead=${encodeURIComponent(doc.lead_id)}&view=chat`
  } catch {
    return null
  }
}

/** One conversation in full, oldest first, with a reply box: WhatsApp while the 24-hour window is open, and website chats. */
export default function InboxThreadPage() {
  const { id } = useParams<{ id: string }>()
  const [doc, setDoc] = React.useState<InboxThreadFull | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [busy, setBusy] = React.useState(false)
  const [reading, setReading] = React.useState(false)   // our approved message is on screen to read before it goes
  const [passed, setPassed] = React.useState<PassResult | null>(null)  // keeps the WhatsApp link on screen after the reload
  const end = React.useRef<HTMLDivElement>(null)
  const router = useRouter()

  const load = React.useCallback(() => {
    setError(null)
    inboxApi.thread(id).then(setDoc).catch((e) => setError(errorMessage(e)))
  }, [id])
  React.useEffect(() => {
    let live = true
    setError(null)
    inboxApi.thread(id).then(async (d) => {
      const page = await leadPageOf(d)
      if (!live) return
      // replace, not push: the browser's Back goes to the Inbox list, not to this address and forward again
      if (page) router.replace(page)
      else setDoc(d)
    }).catch((e) => { if (live) setError(errorMessage(e)) })
    return () => { live = false }
    // the router is the same one for the life of the page
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])
  // braces: Chrome's scrollIntoView now returns a Promise, and an effect that returns one crashes the page on leaving it
  // ('destroy is not a function': every Inbox link from a conversation showed the error page)
  React.useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [doc?.thread.length])

  async function markDone() {
    setBusy(true)
    setError(null)
    try {
      setDoc(await inboxApi.done(id))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  async function followUp() {
    if (!doc?.lead_id) return
    setBusy(true)
    setError(null)
    try {
      await inboxApi.startWithLead(doc.lead_id)
      setDoc(await inboxApi.thread(id))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  // A website chat whose buyer left a WhatsApp number: carry on on WhatsApp from our number. The server sends our approved
  // message when they have not written there in 24 hours, so nobody needs to see the number (owner, 18 Dec 2026)
  async function toWhatsapp() {
    if (!doc?.lead_id) return
    setBusy(true)
    setError(null)
    try {
      const r = await inboxApi.startWithLead(doc.lead_id)
      router.push(`/studio/inbox/${encodeURIComponent(r.id)}`)
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }

  if (error && !doc) return <ErrorBox message={error} onRetry={load} />
  if (!doc) return <Spinner />
  async function askPost() {
    setBusy(true)
    setError(null)
    try {
      setDoc(await inboxApi.askPost(id))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const name = doc.name || (doc.role === 'agent' ? 'Agent' : doc.channel === 'website' ? 'Website visitor' : 'Buyer')
  return (
    <div className="space-y-4">
      <Link href="/studio/inbox" className="inline-flex min-h-[44px] items-center font-semibold text-blue-700">&lsaquo; Inbox</Link>
      <PageTitle>{name}</PageTitle>
      <div className="flex flex-wrap items-center gap-1.5 text-sm">
        <span className={'rounded-full px-2 py-0.5 text-xs font-semibold ' + (CHANNEL_CHIP[doc.channel] ?? CHANNEL_CHIP.website)}>{CHANNEL_LABEL[doc.channel] ?? doc.channel}</span>
        <span className={'rounded-full px-2 py-0.5 text-xs font-semibold ' + (doc.role === 'agent' ? 'bg-sky-100 text-sky-800' : 'bg-orange-100 text-orange-800')}>{doc.role === 'agent' ? 'Agent' : 'Buyer'}</span>
        {doc.phone && <span className="text-gray-600">{doc.phone}</span>}
        {doc.lead_id && <Link href={`/studio/leads/${encodeURIComponent(doc.lead_id)}`} className="font-semibold text-blue-700 underline">Open lead</Link>}
      </div>
      {doc.project && (
        <p className="text-sm text-gray-800" data-testid="thread-project">
          About{' '}
          <a href={doc.project.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-blue-700 underline">{doc.project.name} ↗</a>
        </p>
      )}
      {doc.summary && <p className="text-sm text-gray-700">Wants: {doc.summary}</p>}
      {doc.post_url && (
        <a href={doc.post_url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center font-semibold text-blue-700 underline">
          Open the post on {doc.channel === 'instagram_comment' ? 'Instagram' : 'Facebook'}
        </a>
      )}
      {doc.passed === 'out' && <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-700">Passed to {doc.passed_to_name || 'an agent'}{doc.passed_at ? ` ${timeAgo(doc.passed_at)}` : ''}. They handle this buyer now.</p>}
      {doc.passed === 'in' && <p className="rounded-xl bg-sky-50 p-3 text-sm font-semibold text-sky-900">{BRAND_NAME} passed this buyer to you. Call or message them soon.</p>}
      {passed ? <PassedNote r={passed} /> : doc.can_pass && <PassBox leadId={doc.lead_id} threadId={id} onPassed={(r) => { setPassed(r); load() }} />}

      <ChatLog messages={doc.thread} threadId={doc.id} whatsapp={doc.channel === 'whatsapp'} label="Messages" />
      <div ref={end} />

      {isComment(doc.channel) ? (
        doc.needs_you ? (
          <section aria-label="Needs you" className="space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-3">
            <p className="text-sm font-semibold text-amber-900">Needs you: {doc.reason || 'please answer this one'}</p>
            <p className="text-sm text-amber-900">Answer under the post on {doc.channel === 'instagram_comment' ? 'Instagram' : 'Facebook'}, then tap Done.</p>
            {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
            <Btn disabled={busy} onClick={markDone}>{busy ? 'Saving...' : 'Done'}</Btn>
          </section>
        ) : (
          <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-700">Comments are answered by the bot. To add something, reply under the post itself.</p>
        )
      ) : doc.opted_out ? (
        <p className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">They replied STOP. Do not message them on WhatsApp.</p>
      ) : doc.role === 'agent' && !doc.can_reply ? (
        <section aria-label="Ask about their post" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
          <p className="text-sm text-gray-700">WhatsApp lets you write freely only within 24 hours of their last message. This sends their latest post&apos;s numbers with Boost, Keep and Remove buttons. When they tap, you can reply here.</p>
          <Btn disabled={busy} onClick={askPost}>{busy ? 'Sending...' : 'Ask: boost, keep or remove?'}</Btn>
        </section>
      ) : doc.can_reply ? (
        <ReplyBox thread={doc} onSent={setDoc} />
      ) : doc.channel === 'whatsapp' ? (
        <section aria-label="Follow-up" className="space-y-2 rounded-2xl border border-gray-200 bg-gray-50 p-3">
          <p className="text-sm text-gray-700">
            {doc.follow_up_sent_at
              ? `Follow-up message sent ${timeAgo(doc.follow_up_sent_at)}. You can write freely once they reply.`
              : 'They have not written in the last 24 hours, so WhatsApp allows only our approved follow-up message.'}
          </p>
          {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
          {doc.lead_id && !(doc.follow_up_sent_at && Date.now() - Date.parse(doc.follow_up_sent_at) < 24 * 3600 * 1000) && (
            reading ? <ApprovedMessage leadId={doc.lead_id} busy={busy} onSend={followUp} />
              : <Btn onClick={() => setReading(true)}>See the follow-up message</Btn>
          )}
        </section>
      ) : (
        <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-700">{doc.channel === 'website' ? 'They have not written in this chat yet. If they leave a number, it is in Leads.' : 'Reply to this one from the Facebook or Instagram inbox.'}</p>
      )}
      {doc.lead_whatsapp && doc.channel !== 'whatsapp' && !isComment(doc.channel) && (
        <section aria-label="Message on WhatsApp" data-testid="to-whatsapp" className="space-y-2 rounded-2xl border border-green-200 bg-green-50 p-3">
          <p className="text-sm text-green-900">
            They left a WhatsApp number{doc.number_hidden ? ' (hidden from you)' : ''}. This messages them from our WhatsApp number. If they have
            not written there in 24 hours, WhatsApp allows only our approved message first; you can write freely once they reply.
          </p>
          {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
          {reading && doc.lead_id ? <ApprovedMessage leadId={doc.lead_id} busy={busy} onSend={toWhatsapp} />
            : <Btn variant="whatsapp" onClick={() => setReading(true)}>Message them on WhatsApp</Btn>}
        </section>
      )}
    </div>
  )
}
