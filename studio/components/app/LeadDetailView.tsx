'use client'
import React, { useEffect, useRef, useState } from 'react'
import { useCan, useChair, useManagesLeads } from '@/components/app/agents/useIsOwner'
import { EditBuyerSheet } from '@/components/app/EditBuyerSheet'
import { ActivityTab } from '@/components/app/lead/ActivityTab'
import { CallLog, type CallResult } from '@/components/app/lead/CallLog'
import { ChatTab } from '@/components/app/lead/ChatTab'
import { DetailsTab } from '@/components/app/lead/DetailsTab'
import { FollowUpSheet } from '@/components/app/lead/FollowUpSheet'
import { LeadHeader } from '@/components/app/lead/LeadHeader'
import { LeadTabs, panelId, tabId, VIEWS, type LeadView } from '@/components/app/lead/LeadTabs'
import { NotInterestedSheet } from '@/components/app/lead/NotInterestedSheet'
import { PassedLead } from '@/components/app/lead/PassedLead'
import { ProjectsTab } from '@/components/app/lead/ProjectsTab'
import { useWide } from '@/components/app/lead/useWide'
import { WhatsAppSheet, type WhatsAppWay } from '@/components/app/lead/WhatsAppSheet'
import { useUrlTab } from '@/components/app/list'
import { DealClosedSheet, LostReasonSheet, MarkSoldPrompt } from '@/components/app/OutcomeSheets'
import { ErrorBox, Spinner } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { whenText } from '@/lib/app/followUp'
import { normalizePhone } from '@/lib/app/format'
import { inboxApi, type InboxThreadFull } from '@/lib/app/inbox'
import { deskApi } from '@/lib/app/leadDesk'
import type { BriefView } from '@/lib/app/buyerMind'
import { addToDraft, shareText } from '@/lib/app/nearby'
import { dealListings } from '@/lib/app/outcomes'
import { useAsync } from '@/lib/app/useAsync'
import { t } from '@shared/strings'
import type { LeadDetail, LeadPatch, Listing, NearbyProject, OutcomeInput, Stage } from '@/lib/app/types'

type Sheet = 'won' | 'lost' | 'not_interested' | 'follow_up' | 'whatsapp' | null
interface Loaded { lead: LeadDetail; listings: Listing[]; threads: InboxThreadFull[] }

const REFRESH_MS = 60_000

/** The server sends naive UTC: read it as UTC. */
const serverTime = (iso: string) => Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')

/** A chat a person can write in now. */
const canWrite = (x: InboxThreadFull) => x.can_reply && !x.opted_out

/**
 * The one page for a lead (docs/plan/agent-teams.md, 22 Dec 2026: "when we open a lead it is too many back and forth, from lead
 * page to chats"). Who they are and the four things done between calls stay on top; chat, details, projects and activity are tabs of
 * the same page on a phone, and on a wide screen the chat has a column of its own beside the other three. Every panel stays mounted,
 * so what was typed in one is there after looking at another.
 */
export function LeadDetailView({ id, doing = null }: { id: string; /** What a card's button asked for (lib/app/leadCard.ts). */ doing?: string | null }) {
  // a page of its own per lead: nothing typed for one buyer can turn up under another
  return <LeadLoader key={id} id={id} doing={doing} />
}

function LeadLoader({ id, doing }: { id: string; doing: string | null }) {
  const { data, error, loading, setData, reload } = useAsync<Loaded>(async () => {
    const [lead, listings, threads] = await Promise.all([api.getLead(id), api.listListings().catch(() => [] as Listing[]),
      // the chats are extra: without them the lead still shows
      inboxApi.forLead(id).catch(() => [] as InboxThreadFull[])])
    return { lead, listings, threads }
  }, [id])
  const approves = useCan('approve_numbers')
  if (loading && !data) return <Spinner />
  if (!data) return <ErrorBox message={error ?? t('notFound')} onRetry={error ? reload : undefined} />
  if (data.lead.passed_to) return <PassedLead lead={data.lead} threads={data.threads} approves={approves} onChanged={reload} />
  return <LeadPage id={id} doing={doing} data={data} setData={setData} reload={reload} loadError={error} />
}

/** Opens on the chat while the buyer waits for an answer, else on the details. */
function firstView({ lead, threads }: Loaded): LeadView {
  return lead.contact?.state === 'waiting_you' || threads.some((x) => x.needs_you) ? 'chat' : 'details'
}

function LeadPage({ id, doing, data, setData, reload, loadError }: {
  id: string
  doing: string | null
  data: Loaded
  setData: React.Dispatch<React.SetStateAction<Loaded | null>>
  reload: () => Promise<void>
  loadError: string | null
}) {
  const { lead, listings, threads } = data
  const titles: Record<string, string> = Object.fromEntries(listings.map((l) => [l.id, l.title]))
  const manages = useManagesLeads()   // admin and presales pass leads on (lib/app/team.ts)
  const chair = useChair()
  const wide = useWide()
  const [opensOn] = useState(() => firstView(data))   // fixed: answering the buyer must not turn the page to another tab
  const [picked, setPicked] = useUrlTab('view', opensOn, VIEWS)
  const page = useRef<HTMLDivElement>(null)
  const view = picked as LeadView
  const setView = (v: LeadView) => {
    if (v === view) return
    setPicked(v)
    // a phone scrolls the whole page: another tab starts at its own top, not halfway down
    const scroller = page.current?.closest('main')
    if (scroller && !wide) scroller.scrollTop = 0
  }
  // beside its own chat column a wide screen shows Details where a phone shows Chat
  const beside: LeadView = view === 'chat' ? 'details' : view
  const shown = (v: LeadView) => (wide ? v === 'chat' || v === beside : v === view)
  const [backHref] = useState(() => ({ inbox: '/studio/inbox', pipeline: '/studio/pipeline' })[new URLSearchParams(window.location.search).get('back') ?? ''] ?? '/studio/leads')

  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [said, setSaid] = useState<string | null>(null)   // what just happened, under the actions
  const [sheet, setSheet] = useState<Sheet>(null)
  const [waWay, setWaWay] = useState<WhatsAppWay | null>(null)   // the WhatsApp sheet opens on this choice
  const [editing, setEditing] = useState(false)
  const [suggest, setSuggest] = useState<NonNullable<LeadDetail['suggest_listing_status']> | null>(null)
  // a call or a status waiting for its note: nothing changes on one tap (5 Dec 2026)
  const [pending, setPending] = useState<{ call: CallResult } | { stage: Stage } | null>(null)
  const [called, setCalled] = useState(false)   // Call was tapped: ask how it went, on whichever tab they come back to
  const [claimed, setClaimed] = useState(false)
  const [showDraft, setShowDraft] = useState(false)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [ownText, setOwnText] = useState<string | null>(null)
  const [brief, setBrief] = useState<BriefView | null>(null)
  const [waitingText, setWaitingText] = useState<string | null>(null)
  const [goTo, setGoTo] = useState<string | null>(null)   // an element to bring into view once its tab is open

  const firstName = lead.name.split(' ')[0]
  // given to this person and not approved for them: everything but the number, and they message the buyer from Studio
  // (owner, 18 Dec 2026; backend tracking/numbers.py). The server sends "" for the number; the page only follows it.
  const hidden = !!lead.phone_locked
  const canBrand = hidden ? !!lead.can_whatsapp : !!normalizePhone(lead.phone)
  const waChat = threads.find((x) => x.channel === 'whatsapp' && canWrite(x)) ?? threads.find((x) => x.channel === 'whatsapp') ?? null

  // ---- keeping the page true ----------------------------------------------------------------------------------------------------
  const version = useRef(0)   // every change made here: an older read must not put the old lead back
  const setLead = (l: LeadDetail) => { version.current++; setData((d) => (d ? { ...d, lead: l } : d)) }
  const quietRead = React.useCallback(async (withLead: boolean) => {
    const mine = version.current
    const [l, th] = await Promise.all([withLead ? api.getLead(id).catch(() => null) : null, inboxApi.forLead(id).catch(() => null)])
    if (mine === version.current && (l || th)) setData((d) => (d ? { ...d, lead: l ?? d.lead, threads: th ?? d.threads } : d))
  }, [id, setData])
  // their answer shows by itself while the page is open, and at once when the person comes back from a call or WhatsApp
  useEffect(() => {
    const look = () => { if (document.visibilityState === 'visible') void quietRead(false) }
    const timer = setInterval(look, REFRESH_MS)
    document.addEventListener('visibilitychange', look)
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', look) }
  }, [quietRead])

  function onThread(x: InboxThreadFull) {
    version.current++
    setData((d) => (d ? { ...d, threads: d.threads.map((o) => (o.id === x.id ? x : o)) } : d))
    void quietRead(true)   // "your move" becomes "their move"
  }

  // a project waiting for a chat that can be answered goes into its box as soon as there is one
  useEffect(() => {
    if (!waitingText) return
    const box = threads.find(canWrite)
    if (!box) return
    setDrafts((d) => ({ ...d, [box.id]: addToDraft(d[box.id], waitingText) }))
    setWaitingText(null)
  }, [threads, waitingText])

  useEffect(() => {
    if (!goTo) return
    const el = document.getElementById(goTo)
    setGoTo(null)
    if (!el) return
    if (el instanceof HTMLTextAreaElement) el.focus({ preventScroll: true })
    el.scrollIntoView?.({ block: 'center' })
  }, [goTo, view])

  const open = (v: LeadView, element?: string) => {
    setView(v)
    if (element) setGoTo(element)
  }
  const show = (s: Sheet) => { setErr(null); setSaid(null); setSheet(s) }

  // ---- changes to the lead --------------------------------------------------------------------------------------------------------
  /** Runs one request; the message of a failed one is in `err`. */
  async function run<T>(f: () => Promise<T>): Promise<T | null> {
    setBusy(true)
    setErr(null)
    setSaid(null)
    try {
      return await f()
    } catch (e) {
      setErr(errorMessage(e))
      return null
    } finally {
      setBusy(false)
    }
  }
  const patch = (p: LeadPatch) => run(async () => {
    const updated = await api.updateLead(id, p)
    setLead(updated)
    return updated
  })
  const askStage = (stage: Stage) => { setErr(null); setPending({ stage }); open('details') }
  async function savePending(text: string) {
    if (!pending) return
    if (await patch({ ...pending, note: text })) {
      setPending(null)
      if ('call' in pending) setCalled(false)
    }
  }
  const cancelPending = () => { setPending(null); setErr(null) }

  function chooseStage(s: Stage) {
    if (s === lead.stage) return
    // Won and Lost ask one quick question first; nothing changes until the sheet is saved.
    if (s === 'won' || s === 'lost') show(s)
    else askStage(s)
  }

  function closeSheets() {
    setSheet(null)
    setSuggest(null)
    setErr(null)
  }

  async function saveOutcome(stage: 'won' | 'lost', outcome: OutcomeInput | undefined, note = '') {
    const updated = await patch({ stage, ...(outcome ? { outcome } : {}), ...(note ? { note } : {}) })
    if (!updated) return
    setSheet(null)
    setPending(null)
    const s = updated.suggest_listing_status
    // Nothing to ask when the listing is already in that state.
    if (s && listings.find((l) => l.id === s.listing_id)?.status !== s.status) setSuggest(s)
  }

  async function markListing() {
    if (!suggest) return
    const l = await run(() => api.setListingStatus(suggest.listing_id, suggest.status))
    if (!l) return
    setData((d) => (d ? { ...d, listings: d.listings.map((x) => (x.id === l.id ? l : x)) } : d))
    setSuggest(null)
  }

  const alertFor = lead.assigned && !chair?.sales_chair ? lead.assigned.name.split(' ')[0] : null
  async function saveFollowUp(iso: string | null) {
    if (!await patch({ reminder_at: iso })) return
    setSheet(null)
    setSaid(iso ? `Follow-up set: ${alertFor ? `${alertFor} gets` : 'you get'} an alert ${whenText(iso)}.` : 'Follow-up removed.')
  }

  async function claim() {
    if (await run(async () => { await deskApi.claim(lead.id); return true })) setClaimed(true)
  }

  // ---- writing to the buyer ------------------------------------------------------------------------------------------------------
  const reply = (threadId: string) => { setSheet(null); open('chat', `reply-${threadId}`) }

  /** The header's WhatsApp. With the number hidden and a chat to answer there is nothing to choose: straight to the reply box. */
  function whatsapp(way: WhatsAppWay | null = null) {
    if (hidden && waChat && canWrite(waChat)) reply(waChat.id)
    else { setWaWay(way ?? (hidden ? 'approved' : null)); show('whatsapp') }
  }

  // a card's button (Leads, Pipeline) opens the page on what was tapped, once: the address forgets it, so a refresh does not repeat it
  useEffect(() => {
    if (!doing) return
    const u = new URL(window.location.href)
    u.searchParams.delete('do')
    window.history.replaceState(window.history.state, '', u.toString())
    if (doing === 'call' && !hidden) setCalled(true)
    else if (doing === 'whatsapp') whatsapp()
    else if (doing === 'reply') { const box = openChat(); if (box) reply(box.id); else if (threads.length) open('chat'); else whatsapp() }
    else if (doing === 'number') open('details', 'lead-number')
    else if (doing === 'assign') open('details', manages ? 'lead-pass' : 'lead-team')
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only what was tapped starts it
  }, [doing])

  // Our WhatsApp number runs on the Cloud API (no phone app), so the message goes out from the server and shows in Chat here. Only the
  // Send under the message's own words calls this (lead/WhatsAppSheet)
  async function messageFromBrand() {
    const r = await run(async () => {
      const got = await inboxApi.startWithLead(lead.id)
      await quietRead(true)
      return got
    })
    setSheet((s) => (s === 'whatsapp' ? null : s))
    if (!r) return
    setSaid(r.sent ? 'Our WhatsApp message went out. You can write freely once they reply.' : 'You can write to them now.')
    open('chat', r.sent ? undefined : `reply-${r.id}`)
  }

  // the buyer brief's reply is offered in the message box until the buyer writes again: then it answers something older
  const lastFromThem = Math.max(0, ...threads.flatMap((x) => x.thread).filter((m) => m.from === 'them' && m.at).map((m) => serverTime(m.at!)))
  const briefStale = !!brief?.at && lastFromThem > serverTime(brief.at)
  const ready = briefStale ? null : brief?.brief?.draft ?? null

  /** The chat this buyer can be answered in now, if any; a website chat they have left only when WhatsApp cannot reach them. */
  const openChat = () => threads.find((x) => canWrite(x) && (x.channel !== 'website' || x.visitor?.here)) ?? (hidden || !canBrand ? threads.find(canWrite) : undefined)

  /** The buyer brief's reply, into that box. A message already half written stays: the reply is offered under it. */
  function sendBrief(words: string) {
    setSaid(null)
    const box = openChat()
    if (box) {
      setDrafts((d) => (d[box.id]?.trim() ? d : { ...d, [box.id]: words }))
      reply(box.id)
    } else {
      setOwnText((had) => (had?.trim() ? had : words))
      open('chat', 'own-text')
    }
  }

  /** A project's name and page, into the box where this buyer can be written to. Never sent from here. */
  function sendProject(p: NearbyProject) {
    const words = shareText(p)
    setSaid(null)
    const box = openChat()
    if (box) {
      setDrafts((d) => ({ ...d, [box.id]: addToDraft(d[box.id], words) }))
      reply(box.id)
    } else if (!hidden && canBrand) {
      setOwnText((had) => addToDraft(had ?? `Hi ${firstName}, you may like this project too:`, words))
      open('chat', 'own-text')
    } else {
      setWaitingText((had) => addToDraft(had ?? '', words))
      open('chat')
    }
  }

  const callPending = pending && 'call' in pending ? pending.call : null
  const callFirst = called || !!callPending
  const callLog = !hidden && (
    <CallLog pending={callPending} busy={busy} error={err} onPick={(call) => { setErr(null); setPending({ call }) }} onSave={savePending} onCancel={cancelPending}
      onDismiss={callFirst ? () => setCalled(false) : undefined} />
  )
  const waits = threads.filter((x) => x.needs_you).length
  const who = chair?.sales_chair ? null : lead.assigned ? `With ${lead.assigned.name.split(' ')[0]}` : lead.holder ? `With ${lead.holder.name}` : chair?.runs_team ? 'Not assigned' : null
  const tabs = <LeadTabs views={wide ? VIEWS.filter((v) => v !== 'chat') : VIEWS} value={wide ? beside : view} onChange={setView} waiting={waits} />
  const problem = err && !sheet && !suggest && !pending ? err : loadError

  const panel = (v: LeadView, children: React.ReactNode) => (
    <div key={v} id={panelId(v)} hidden={!shown(v)} {...(wide && v === 'chat' ? { role: 'region', 'aria-label': 'Chat' } : { role: 'tabpanel', 'aria-labelledby': tabId(v) })}
      className={wide ? 'min-h-0 overflow-y-auto pb-4 pr-1 pt-3' : 'pt-3'}>
      {children}
    </div>
  )

  return (
    // a wide screen: the top stays, and the chat and the rest scroll on their own under it (main's padding is 16 px over, 40 px under)
    <div ref={page} data-testid="lead-page" className={wide ? 'h-[calc(100dvh-3.5rem)] min-h-[480px] flex-col [display:flex]' : 'pb-4'}>
      <div className={wide ? 'flex-none pb-1' : 'sticky -top-4 z-20 -mx-4 -mt-4 bg-gray-50 px-4 pt-1 shadow-[0_1px_0_#e5e7eb] [@media(max-height:460px)]:static'}>
        <LeadHeader lead={lead} hidden={hidden} backHref={backHref} busy={busy} who={who}
          onEdit={() => { setSaid(null); setEditing(true) }}
          onStage={() => open('details', 'lead-stage')}
          onWho={() => open('details', 'lead-team')}
          onCall={() => setCalled(true)}
          onAskNumber={() => open('details', 'lead-number')}
          onWhatsapp={() => whatsapp()}
          onFollowUp={() => show('follow_up')}
          onNotInterested={() => show('not_interested')}
          onReopen={() => askStage('contacted')} />
        {!wide && <div className="mt-1">{tabs}</div>}
      </div>

      {(said || problem || (callFirst && callLog)) && (
        <div className="flex-none space-y-2 pt-2">
          {said && <p role="status" className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900">{said}</p>}
          {problem && <ErrorBox message={problem} onRetry={problem === loadError ? reload : undefined} />}
          {callFirst && callLog}
        </div>
      )}

      <div className={wide ? 'mt-2 min-h-0 flex-1 grid-cols-2 grid-rows-[minmax(0,1fr)] gap-4 border-t border-gray-200 [display:grid]' : ''}>
        {panel('chat', (
          <ChatTab lead={lead} threads={threads} hidden={hidden} canBrand={canBrand} busy={busy} shown={shown('chat')} drafts={drafts}
            onDraft={(k, text) => setDrafts((d) => ({ ...d, [k]: text }))} onThread={onThread} onBrand={() => whatsapp('approved')}
            ownText={ownText} onOwnText={setOwnText} waitingText={waitingText} showDraft={showDraft} onShowDraft={() => setShowDraft(true)}
            ready={ready} onCloseOwn={() => { setOwnText(null); setShowDraft(false) }} />
        ))}
        <div className={wide ? 'min-h-0 flex-col [display:flex]' : ''}>
          {wide && tabs}
          {panel('details', (
            <DetailsTab lead={lead} titles={titles} hidden={hidden} busy={busy} error={err} claimed={claimed} canPass={manages && !lead.handover}
              callLog={callFirst ? null : callLog} pendingStage={pending && 'stage' in pending ? pending.stage : null}
              onStage={chooseStage} onSaveStage={savePending} onCancelStage={cancelPending} onReopen={() => askStage('contacted')}
              onFollowUp={() => show('follow_up')} onSchedule={() => askStage('site_visit')} onClaim={claim} onLead={setLead} onActivity={() => setView('activity')}
              briefStale={briefStale} onBrief={setBrief} onUseBrief={sendBrief}
              onDraftFollowUp={() => {
                if (!hidden) { setShowDraft(true); open('chat') } else if (canBrand) whatsapp()
              }} />
          ))}
          {panel('projects', <ProjectsTab lead={lead} active={shown('projects')} onSend={sendProject} />)}
          {panel('activity', <ActivityTab lead={lead} titles={titles} busy={busy} onAddNote={async (note) => !!await patch({ note })} />)}
        </div>
      </div>

      {editing && <EditBuyerSheet lead={lead} onDismiss={() => setEditing(false)} onSaved={(msg) => { setEditing(false); setSaid(msg); void reload() }} />}
      {sheet === 'follow_up' && <FollowUpSheet lead={lead} alertFor={alertFor} busy={busy} error={err} onSave={saveFollowUp} onDismiss={closeSheets} />}
      {sheet === 'whatsapp' && (
        <WhatsAppSheet lead={lead} hidden={hidden} canBrand={canBrand} chat={waChat} busy={busy} start={waWay} ownText={ownText} onOwnText={setOwnText} ready={ready} onReply={() => waChat && reply(waChat.id)} onBrand={messageFromBrand} onDismiss={closeSheets} />
      )}
      {sheet === 'not_interested' && (
        <NotInterestedSheet name={firstName} busy={busy} error={err} onSave={(note) => saveOutcome('lost', { lost_reason: 'not_interested' }, note)} onDismiss={closeSheets} />
      )}
      {sheet === 'won' && (
        <DealClosedSheet
          listings={dealListings(listings, lead.first_listing_id)}
          defaultListingId={lead.first_listing_id}
          busy={busy}
          error={err}
          onSave={(o) => saveOutcome('won', o)}
          onDismiss={closeSheets}
        />
      )}
      {sheet === 'lost' && (
        <LostReasonSheet busy={busy} error={err} onPick={(o) => saveOutcome('lost', o)} onDismiss={closeSheets} />
      )}
      {suggest && (
        <MarkSoldPrompt
          label={titles[suggest.listing_id]}
          status={suggest.status}
          busy={busy}
          error={err}
          onYes={markListing}
          onDismiss={closeSheets}
        />
      )}
    </div>
  )
}
