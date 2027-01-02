'use client'
import React, { useEffect, useRef, useState } from 'react'
import { useCan, useChair, useManagesLeads } from '@/components/app/agents/useIsOwner'
import { useBuyerBrief } from '@/components/app/BuyerBrief'
import { EditBuyerSheet } from '@/components/app/EditBuyerSheet'
import { ActivityTab } from '@/components/app/lead/ActivityTab'
import { AiLine } from '@/components/app/lead/AiLine'
import { CallLog, type CallResult } from '@/components/app/lead/CallLog'
import { ChatTab } from '@/components/app/lead/ChatTab'
import { DetailsTab } from '@/components/app/lead/DetailsTab'
import { FollowUpSheet } from '@/components/app/lead/FollowUpSheet'
import { LeadHeader } from '@/components/app/lead/LeadHeader'
import { LeadTabs, panelId, tabId, VIEWS, type LeadView } from '@/components/app/lead/LeadTabs'
import { ProjectsTab } from '@/components/app/lead/ProjectsTab'
import { Suggestion } from '@/components/app/lead/Suggestion'
import { useWide } from '@/components/app/lead/useWide'
import { WhatsAppSheet } from '@/components/app/lead/WhatsAppSheet'
import { useUrlTab } from '@/components/app/list'
import { MoveLead, type MoveStart } from '@/components/app/MoveLead'
import { ErrorBox, Spinner } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { whenText } from '@/lib/app/followUp'
import { normalizeBuyerPhone } from '@/lib/app/format'
import { inboxApi, type InboxThreadFull } from '@/lib/app/inbox'
import { deskApi } from '@/lib/app/leadDesk'
import { FINISHED_NOTE, FinishedAsk } from '@/components/app/FinishedAsk'
import type { BriefView } from '@/lib/app/buyerMind'
import { addToDraft, shareText } from '@/lib/app/nearby'
import { columnOf, DEFAULT_COLUMNS, isUnassigned } from '@/lib/app/pipeline'
import { useAsync } from '@/lib/app/useAsync'
import { t } from '@shared/strings'
import type { Stage } from '@/lib/app/stages'
import type { LeadDetail, LeadPatch, Listing, NearbyProject, PipelineColumn } from '@/lib/app/types'

type Sheet = 'follow_up' | 'whatsapp' | null
/** What the screen a lead opens over gives it (components/app/leads/LeadPanel). */
interface Around {
  /** What a card's button asked for (lib/app/leadCard.ts). */
  doing: string | null
  columns: PipelineColumn[]
  /** ← → and ✕, first of all on the lead. */
  top: React.ReactNode
  /** The next lead of the list being worked through; absent on the last. */
  onNext?: () => void
  onChanged?: () => void
}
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
 *
 * A lead passed to an agent opens the same page with the same four tabs and, for the desk that passed it, every action (owner,
 * 25 Dec 2026: "all tabs and functionality needs to be there, chat etc"): call, WhatsApp, follow-up, edit, notes, stage, or take it
 * back. The server allows each for a seat with assign_leads (tracking.update_stage and edit_lead, inbox.start with `passed`). Anyone
 * else on the desk only looks: no actions, no new way to write.
 */
export function LeadDetailView({ doing = null, columns = DEFAULT_COLUMNS, top = null, ...rest }: Partial<Around> & { id: string }) {
  // a page of its own per lead: nothing typed for one buyer can turn up under another
  return <LeadLoader key={rest.id} doing={doing} columns={columns} top={top} {...rest} />
}

function LeadLoader({ id, ...around }: Around & { id: string }) {
  const { data, error, loading, setData, reload } = useAsync<Loaded>(async () => {
    const [lead, listings, threads] = await Promise.all([api.getLead(id), api.listListings().catch(() => [] as Listing[]),
      // the chats are extra: without them the lead still shows
      inboxApi.forLead(id).catch(() => [] as InboxThreadFull[])])
    return { lead, listings, threads }
  }, [id])
  const approves = useCan('approve_numbers')
  if (loading && !data) return <>{around.top}<Spinner /></>
  if (!data) return <div className="space-y-3">{around.top}<ErrorBox message={error ?? t('notFound')} onRetry={error ? reload : undefined} /></div>
  return <LeadPage id={id} {...around} data={data} setData={setData} reload={reload} loadError={error} approves={approves} />
}

/** Opens on the chat while the buyer waits for an answer, else on the details. */
function firstView({ lead, threads }: Loaded): LeadView {
  return lead.contact?.state === 'waiting_you' || threads.some((x) => x.needs_you) ? 'chat' : 'details'
}

function LeadPage({ id, doing, columns, top, onNext, onChanged, data, setData, reload, loadError, approves }: Around & {
  id: string
  /** May give a passed lead's agent the number, or hide it again (NumberApprovePanel). */
  approves: boolean
  data: Loaded
  setData: React.Dispatch<React.SetStateAction<Loaded | null>>
  reload: () => Promise<void>
  loadError: string | null
}) {
  const { lead, listings, threads } = data
  const titles: Record<string, string> = Object.fromEntries(listings.map((l) => [l.id, l.title]))
  const manages = useManagesLeads()   // admin and presales pass leads on (lib/app/team.ts)
  // passed to an agent who works it now: the desk that gave it out does everything here too (the server's assign_leads), anyone
  // else on the desk only looks
  const passedTo = lead.passed_to || null
  const canMove = !passedTo || manages
  const lookOnly = !canMove
  const chair = useChair()
  const wide = useWide()
  const [opensOn] = useState(() => firstView(data))   // fixed: answering the buyer must not turn the page to another tab
  const [picked, setPicked] = useUrlTab('view', opensOn, VIEWS)
  const page = useRef<HTMLDivElement>(null)
  const side = useRef<HTMLDivElement>(null)   // on a computer, what scrolls beside the chat
  const view = picked as LeadView
  // beside its own chat column a wide screen shows Details where a phone shows Chat
  const beside: LeadView = view === 'chat' ? 'details' : view
  const setView = (v: LeadView) => {
    if (v === view) return
    setPicked(v)
    // a phone scrolls the whole lead: another tab starts at its own top, not halfway down
    const scroller = wide ? ((v === 'chat' ? 'details' : v) === beside ? null : side.current) : page.current?.closest('[data-lead-scroll]')
    if (scroller) scroller.scrollTop = 0
  }
  const shown = (v: LeadView) => (wide ? v === 'chat' || v === beside : v === view)

  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [said, setSaid] = useState<string | null>(null)   // what just happened, under the actions
  const [owed, setOwed] = useState<{ label: string } | null>(null)   // still open after a note just written: ask if it is finished
  const [sheet, setSheet] = useState<Sheet>(null)
  const [editing, setEditing] = useState(false)
  const [moving, setMoving] = useState<{ to?: PipelineColumn; start?: MoveStart } | null>(null)
  // a call waiting for its note: nothing changes on one tap (5 Dec 2026)
  const [pending, setPending] = useState<CallResult | null>(null)
  const [called, setCalled] = useState(false)   // Call was tapped: ask how it went, on whichever tab they come back to
  const [claimed, setClaimed] = useState(false)
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [brief, setBrief] = useState<BriefView | null>(null)
  const [waitingText, setWaitingText] = useState<string | null>(null)
  const mind = useBuyerBrief(id, setBrief)
  const [goTo, setGoTo] = useState<string | null>(null)   // an element to bring into view once its tab is open

  // given to this person and not approved for them: everything but the number, and they message the buyer from Studio
  // (owner, 18 Dec 2026; backend tracking/numbers.py). The server sends "" for the number; the page only follows it.
  const hidden = !!lead.phone_locked
  const canBrand = hidden ? !!lead.can_whatsapp : !!normalizeBuyerPhone(lead.phone)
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
    onChanged?.()
    return updated
  })
  /** Every move goes through MoveLead, which asks what that move needs and saves it; the board does the same. */
  const moveTo = (stage: Stage) => { setErr(null); setMoving({ to: columns.find((c) => c.stage === stage) ?? columnOf({ stage }, DEFAULT_COLUMNS) }) }
  async function saveCall(note: string, then?: () => void) {
    if (!pending || !await patch({ call: pending, note })) return
    setPending(null)
    setCalled(false)
    if (then) then()
    else setMoving({ start: 'next' })   // no call ends without a next step
  }
  const closeSheets = () => { setSheet(null); setErr(null) }

  // on a passed lead the desk's own follow-up rings for whoever set it (inbox/reminders.who), not the agent's sales person
  const alertFor = !passedTo && lead.assigned && !chair?.sales_chair ? lead.assigned.name.split(' ')[0] : null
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

  /** The header's WhatsApp: straight to the reply box when there is a chat to write in, else our approved message to read. */
  function whatsapp() {
    if (lookOnly) return   // only the desk that gave it out writes to them besides the agent
    if (waChat && canWrite(waChat)) reply(waChat.id)
    else show('whatsapp')
  }

  // a card's button (Leads, Pipeline) opens the page on what was tapped, once: the address forgets it, so a refresh does not repeat it
  useEffect(() => {
    if (!doing) return
    const u = new URL(window.location.href)
    u.searchParams.delete('do')
    window.history.replaceState(window.history.state, '', u.toString())
    if (lookOnly && (doing === 'call' || doing === 'whatsapp' || doing === 'reply' || doing === 'assign')) open('details', 'lead-passed')
    else if (doing === 'call' && !hidden) setCalled(true)
    else if (doing === 'whatsapp') whatsapp()
    else if (doing === 'reply') { const box = openChat(); if (box) reply(box.id); else if (threads.length) open('chat'); else whatsapp() }
    else if (doing === 'number') open('details', 'lead-number')
    else if (doing === 'visit' || doing === 'next') setMoving({ start: doing })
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
  const lastNoted = Math.max(0, ...lead.notes.map((n) => serverTime(n.ts)))
  const briefStale = !!brief?.at && Math.max(lastFromThem, lastNoted) > serverTime(brief.at)
  const ready = briefStale ? null : brief?.brief?.draft ?? null

  /** The chat this buyer can be answered in now, if any; a website chat they have left only when WhatsApp cannot reach them. */
  const openChat = () => threads.find((x) => canWrite(x) && (x.channel !== 'website' || x.visitor?.here)) ?? (hidden || !canBrand ? threads.find(canWrite) : undefined)

  const writesNow = `${passedTo} writes to them now and there is no chat with us to answer.`

  /** A suggested reply, into that box. A message already half written stays: the reply is offered under it. */
  function sendBrief(words: string) {
    setSaid(null)
    const box = openChat()
    if (box) {
      setDrafts((d) => (d[box.id]?.trim() ? d : { ...d, [box.id]: words }))
      reply(box.id)
    } else if (lookOnly) {
      setSaid(writesNow)
    } else {
      whatsapp()   // the sheet says why only our approved message can go, and shows it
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
    } else if (lookOnly) {
      setSaid(writesNow)
    } else {
      setWaitingText((had) => addToDraft(had ?? '', words))
      open('chat')
    }
  }

  const callFirst = called || !!pending
  const callLog = !hidden && !lookOnly && (
    <CallLog pending={pending} busy={busy} error={err} onPick={(call) => { setErr(null); setPending(call) }} onSave={saveCall} onSaveNext={onNext && ((note) => saveCall(note, onNext))}
      onCancel={() => { setPending(null); setErr(null) }}
      onDismiss={callFirst ? () => setCalled(false) : undefined} />
  )
  const waits = threads.filter((x) => x.needs_you).length
  const who = passedTo ? `With ${passedTo}` : chair?.sales_chair ? null : lead.assigned ? `With ${lead.assigned.name.split(' ')[0]}` : lead.holder ? `With ${lead.holder.name}` : chair?.runs_team ? 'Not assigned' : null
  const tabs = <LeadTabs views={wide ? VIEWS.filter((v) => v !== 'chat') : VIEWS} value={wide ? beside : view} onChange={setView} waiting={waits} />
  const problem = err && !sheet && !pending ? err : loadError

  // on a computer the chat is a column that scrolls by itself, its panel the scroller (owner, 2 Jan 2027: "Scroll bar for both chat
  // and details, desktops")
  const panel = (v: LeadView, children: React.ReactNode) => {
    const column = wide && v === 'chat'
    return (
      <div key={v} id={panelId(v)} hidden={!shown(v)} {...(column ? { role: 'region', 'aria-label': 'Chat', 'data-lead-scroll': true } : { role: 'tabpanel', 'aria-labelledby': tabId(v) })}
        className={`relative pt-3 ${column ? 'min-h-0 flex-col overflow-y-auto overscroll-contain pr-2 [display:flex]' : ''}`}>
        {children}
      </div>
    )
  }
  const draftFollowUp = () => { if (openChat() || lookOnly || !canBrand) open('chat'); else whatsapp() }
  // under the chat on a phone, one line until asked for; on a computer it is with the rest of the AI's words (lead/AiLine)
  const suggestion = !wide && !lookOnly && <Suggestion mind={mind} stale={briefStale} canSend={!!openChat()} onUse={sendBrief} compact />

  return (
    // a phone has one scroll for the whole page, with the top staying put (owner, 30 Dec 2026); a computer has one for each column
    <div ref={page} data-testid="lead-page" className={wide ? 'h-full flex-col [display:flex]' : 'pb-4'}>
      <div className={`sticky -top-4 z-20 -mx-4 -mt-4 flex-none bg-gray-50 px-4 shadow-[0_1px_0_#e5e7eb] [@media(max-height:460px)]:static ${wide ? 'py-2 lg:-mx-6 lg:px-6' : 'pt-1'}`}>
        <LeadHeader lead={lead} top={top} wide={wide} hidden={hidden} passed={lookOnly} state={columnOf(lead, columns).name} busy={busy} who={who}
          onEdit={() => { setSaid(null); setEditing(true) }}
          onStage={() => open('details', lookOnly ? 'lead-passed' : 'lead-stage')}
          onWho={() => open('details', passedTo ? 'lead-passed' : 'lead-team')}
          onTakeBack={passedTo && manages ? () => { setErr(null); setMoving({}) } : undefined}
          onCall={() => { setCalled(true); if (wide) setView('details') }}
          onAskNumber={() => open('details', 'lead-number')}
          onWhatsapp={whatsapp}
          onFollowUp={() => show('follow_up')}
          onReopen={() => moveTo('contacted')} />
        {!wide && <div className="mt-1">{tabs}</div>}
      </div>

      {(said || owed || problem || (!wide && callFirst && callLog)) && (
        <div className="flex-none space-y-2 pt-2">
          {owed && <FinishedAsk label={owed.label} busy={busy} onNotYet={() => setOwed(null)}
            onYes={() => void run(async () => {
              await deskApi.done(id, FINISHED_NOTE)
              setOwed(null)
              setSaid('Marked done.')
              void quietRead(false)
            })} />}
          {said && <p role="status" className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900">{said}</p>}
          {problem && <ErrorBox message={problem} onRetry={problem === loadError ? reload : undefined} />}
          {!wide && callFirst && callLog}
        </div>
      )}

      <div className={wide ? 'min-h-0 flex-1 grid-cols-[minmax(0,1fr)_380px] grid-rows-[minmax(0,1fr)] gap-5 [display:grid]' : ''}>
        {panel('chat', (
          <ChatTab lead={lead} threads={threads} fill={wide} passedTo={lookOnly ? passedTo : null} canBrand={canBrand} busy={busy} shown={shown('chat')} drafts={drafts}
            onDraft={(k, text) => setDrafts((d) => ({ ...d, [k]: text }))} onThread={onThread} onBrand={whatsapp} waitingText={waitingText} ready={ready}
            suggestion={suggestion || null}
            onAddNote={async (note) => {
              const ok = !!await patch({ note })
              if (ok) {
                void quietRead(false)
                deskApi.request(id).then((r) => setOwed(r?.request ?? null), () => undefined)
              }
              return ok
            }}
            onBotOn={() => void patch({ bot: 'on' }).then(() => quietRead(false))}
            onSent={(msg) => { setSaid(msg); void quietRead(true) }} />
        ))}
        <div className={wide ? 'min-h-0 flex-col [display:flex]' : ''}>
          {wide && (
            <div className="flex-none space-y-1 pt-3">
              <AiLine lead={lead} mind={mind} stale={briefStale} hidden={hidden} busy={busy} onSchedule={() => moveTo('site_visit')} onFollowUp={draftFollowUp} onUse={sendBrief} />
              {tabs}
            </div>
          )}
          <div ref={side} className={wide ? 'min-h-0 flex-1 overflow-y-auto overscroll-contain pb-4 pr-2' : ''}>
            {panel('details', (
              <DetailsTab lead={lead} titles={titles} hidden={hidden} passedTo={passedTo} canMove={canMove} approves={approves} columns={columns} busy={busy} claimed={claimed} canPass={manages && !lead.handover}
                callLog={callFirst && !wide ? null : callLog} ai={!wide}
                onMove={(to) => setMoving({ to })} onVisit={(start) => setMoving({ start })} onReopen={() => moveTo('contacted')}
                onFollowUp={() => show('follow_up')} onSchedule={() => moveTo('site_visit')} onClaim={claim} onLead={setLead} onActivity={() => setView('activity')}
                briefStale={briefStale} mind={mind} onUseBrief={sendBrief} onDraftFollowUp={draftFollowUp} />
            ))}
            {panel('projects', <ProjectsTab lead={lead} active={shown('projects')} onSend={sendProject} />)}
            {panel('activity', <ActivityTab lead={lead} titles={titles} />)}
          </div>
        </div>
      </div>

      {editing && <EditBuyerSheet lead={lead} onDismiss={() => setEditing(false)} onSaved={(msg) => { setEditing(false); setSaid(msg); void reload() }} />}
      {sheet === 'follow_up' && <FollowUpSheet lead={lead} alertFor={alertFor} busy={busy} error={err} onSave={saveFollowUp} onDismiss={closeSheets} />}
      {sheet === 'whatsapp' && (
        <WhatsAppSheet lead={lead} canBrand={canBrand} chat={waChat} busy={busy} onReply={() => waChat && reply(waChat.id)} onBrand={messageFromBrand} onDismiss={closeSheets} />
      )}
      {moving && (
        <MoveLead lead={lead} {...moving} holder={passedTo} listings={passedTo ? [] : listings} columns={columns} desk={manages}
          canAssign={!passedTo && isUnassigned(lead)} onNext={onNext}
          onChanged={(updated) => { if (updated) setLead(updated); else void reload(); onChanged?.() }} onClose={() => setMoving(null)} />
      )}
    </div>
  )
}
