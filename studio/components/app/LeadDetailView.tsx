'use client'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import React, { useState } from 'react'
import { BuyerBrief } from '@/components/app/BuyerBrief'
import { EditBuyerSheet } from '@/components/app/EditBuyerSheet'
import { LeadConversations } from '@/components/app/LeadConversations'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { Trail } from '@/components/app/LiveNow'
import { PassBox } from '@/components/app/PassBox'
import { useManagesLeads } from '@/components/app/agents/useIsOwner'
import { AiSummaryCard, DraftPanel, FollowUpDue, MatchesList, RequirementChips } from '@/components/app/LeadPanels'
import { DealClosedSheet, LostReasonSheet, MarkSoldPrompt, OutcomeSummary } from '@/components/app/OutcomeSheets'
import { ProjectLine } from '@/components/app/ProjectLine'
import { ABOVE_TAB_BAR, Btn, ErrorBox, LinkBtn, STAGES, Spinner, TempChip, inputCls } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { buyerText, displayPhone, normalizePhone, timeAgo, waDigits } from '@/lib/app/format'
import { aboutLine } from '@/lib/app/live'
import { cameFromLine, CONTACT_TONE, contactLine, eventLabel, pagesReadLine, sourceLabel } from '@/lib/app/leads'
import { inboxApi, type InboxThreadFull } from '@/lib/app/inbox'
import { deskApi } from '@/lib/app/leadDesk'
import { dealListings } from '@/lib/app/outcomes'
import { whatsappChatUrl } from '@/lib/app/share'
import { t } from '@shared/strings'
import { useAsync } from '@/lib/app/useAsync'
import type { LeadDetail, LeadPatch, Listing, OutcomeInput, Stage } from '@/lib/app/types'
import type { LiveStory } from '@/lib/app/live'

type Sheet = 'won' | 'lost' | null

/** The site pages named in a line ("enquired on /projects/x") open the page itself, so the owner sees what the buyer saw. */
function PageLinks({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\/[^\s·()]+)/).map((part, i) =>
        part.startsWith('/') ? (
          <a key={i} href={part} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">{part}</a>
        ) : (
          part
        ),
      )}
    </>
  )
}

function VisitEntry({ s }: { s: LiveStory }) {
  const [open, setOpen] = useState(false)
  const time = s.start === s.end ? s.start : `${s.start}–${s.end}`
  const from = sourceLabel(s.came_from) || 'Direct'
  const about = aboutLine(s)
  return (
    <li className="rounded-xl border border-gray-200 bg-white">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
        className="flex min-h-[44px] w-full items-start gap-2 px-3 py-2 text-left">
        <span className="w-[5.5rem] shrink-0 pt-0.5 text-sm tabular-nums text-gray-500">{time}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold text-gray-900">
            From {from}{s.here_now && <span className="ml-1 text-xs font-semibold text-green-700">here now</span>}
          </span>
          <span className="block text-sm text-gray-600">
            {s.pages} page{s.pages === 1 ? '' : 's'}{s.read_s ? ` · read ${Math.round(s.read_s / 60)} min` : ''} · first: {s.landing}
          </span>
          {about && <span className="block text-xs text-gray-500">{about}</span>}
          {s.did.length > 0 && (
            <span className="mt-1 flex flex-wrap gap-1">
              {s.did.map((d, i) => <span key={i} className="rounded-full bg-green-50 px-2 py-0.5 text-xs font-semibold text-green-800">{d.what}</span>)}
            </span>
          )}
        </span>
        <span aria-hidden className="mt-1 text-gray-400">{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="border-t border-gray-100 px-3 py-2">
          <Trail cameFrom={s.came_from} outside={s.outside} searched={s.searched} steps={s.steps} did={s.did} hereNow={s.here_now} pages={s.pages} />
        </div>
      )}
    </li>
  )
}

function VisitTrails({ visits }: { visits: LiveStory[] }) {
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">Site visits</h2>
      <ul className="space-y-2">
        {visits.map((s, i) => <VisitEntry key={i} s={s} />)}
      </ul>
    </section>
  )
}

export function LeadDetailView({ id }: { id: string }) {
  const { data, error, loading, setData, reload } = useAsync(async () => {
    const [lead, listings, threads] = await Promise.all([api.getLead(id), api.listListings().catch(() => [] as Listing[]),
      // the chats are extra: without them the lead still shows
      inboxApi.forLead(id).catch(() => [] as InboxThreadFull[])])
    return { lead, listings, threads, titles: Object.fromEntries(listings.map((l) => [l.id, l.title])) as Record<string, string> }
  }, [id])
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [showDraft, setShowDraft] = useState(false)
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState<string | null>(null)
  const [sheet, setSheet] = useState<Sheet>(null)
  const [suggest, setSuggest] = useState<NonNullable<LeadDetail['suggest_listing_status']> | null>(null)
  // a call or a status waiting for its note: nothing changes on one tap (5 Dec 2026)
  const [pending, setPending] = useState<{ call: 'answered' | 'no_answer' } | { stage: Stage } | null>(null)
  const router = useRouter()
  const owner = useManagesLeads()   // admin and presales pass leads on (lib/app/team.ts)

  if (loading && !data) return <Spinner />
  if (error || !data) return <ErrorBox message={error ?? t('notFound')} />
  const { lead, titles, listings, threads } = data
  const contact = contactLine(lead.contact)

  /** Returns the updated lead, or null when the request failed (the message is in `err`). */
  async function patch(p: LeadPatch, clearNote = false): Promise<LeadDetail | null> {
    setBusy(true)
    setErr(null)
    try {
      const updated = await api.updateLead(id, p)
      setData({ ...data!, lead: updated })
      if (clearNote) setNote('')
      return updated
    } catch (e) {
      setErr(errorMessage(e))
      return null
    } finally {
      setBusy(false)
    }
  }
  const update = (stage: Stage) => { setErr(null); setPending({ stage }) }
  async function savePending(text: string) {
    if (!pending) return
    const done = await patch({ ...pending, note: text })
    if (done) setPending(null)
  }
  // A note alone never touches the stage (and so never touches a stored deal outcome).
  const addNote = () => patch({ note: note.trim() }, true)

  function chooseStage(s: Stage) {
    if (s === lead.stage) return
    setErr(null)
    // Won and Lost ask one quick question first; nothing changes until the sheet is saved.
    if (s === 'won' || s === 'lost') setSheet(s)
    else update(s)
  }

  function closeSheets() {
    setSheet(null)
    setSuggest(null)
    setErr(null)
  }

  async function saveOutcome(stage: 'won' | 'lost', outcome: OutcomeInput | undefined) {
    const updated = await patch({ stage, ...(outcome ? { outcome } : {}) })
    if (!updated) return
    setSheet(null)
    const s = updated.suggest_listing_status
    // Nothing to ask when the listing is already in that state.
    if (s && listings.find((l) => l.id === s.listing_id)?.status !== s.status) setSuggest(s)
  }

  async function markListing() {
    if (!suggest) return
    setBusy(true)
    setErr(null)
    try {
      const l = await api.setListingStatus(suggest.listing_id, suggest.status)
      setData({ ...data!, listings: data!.listings.map((x) => (x.id === l.id ? l : x)) })
      setSuggest(null)
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  // Our WhatsApp number runs on the Cloud API (no phone app), so the message goes out from the server and the chat opens in the Inbox
  async function messageFromBrand() {
    setBusy(true)
    setErr(null)
    try {
      const r = await inboxApi.startWithLead(lead.id)
      router.push(`/studio/inbox/${encodeURIComponent(r.id)}`)
    } catch (e) {
      setErr(errorMessage(e))
      setBusy(false)
    }
  }

  const firstName = lead.name.split(' ')[0]
  if (lead.passed_to) {
    // the owner's look at a buyer he passed: the agent works the lead now, so nothing here changes it
    return (
      <div className="space-y-4 pb-4">
        <div className="flex items-center gap-2">
          <Link href="/studio/leads?tab=passed" className="flex min-h-[44px] min-w-[44px] items-center text-xl" aria-label={t('back')}>←</Link>
          <h1 className="flex-1 truncate text-xl font-bold">{lead.name}</h1>
        </div>
        <p className="rounded-xl bg-sky-50 p-3 text-sm font-semibold text-sky-900">Passed to {lead.passed_to}. They work this lead now; you see it here as it was passed.</p>
        <p className="text-gray-600">{displayPhone(lead.phone)}</p>
      <ProjectLine project={lead.project} bhk={lead.requirement?.bhk ?? null} />
        {lead.handover && (
          <section aria-label="What the agent got" className="space-y-1 rounded-2xl border border-gray-200 bg-white p-3">
            <h2 className="font-semibold">What {lead.passed_to} got{lead.handover.at ? ` ${timeAgo(lead.handover.at)}` : ''}</h2>
            <p className="whitespace-pre-line break-words text-sm text-gray-900">{lead.handover.text}</p>
          </section>
        )}
        <LeadConversations threads={threads} />
      </div>
    )
  }
  if (lead.phone_locked) {
    // passed to this agent and not claimed yet: the number shows once they tap Claim (owner, 6 Dec 2026)
    return <ClaimFirst lead={lead} threads={threads} onClaimed={reload} />
  }
  // Top to bottom (2026-11-19): who they are; Call and WhatsApp, kept in reach while scrolling; how the call went; what they
  // said; the stage and the next follow-up, which change most; then the assistant and the rest. The page used to give five ways
  // to reach the buyer in five places and put the stage below two screens of cards.
  return (
    <div className="space-y-4 pb-4">
      <div className="flex items-center gap-2">
        <Link href="/studio/leads" className="flex min-h-[44px] min-w-[44px] items-center text-xl" aria-label={t('back')}>←</Link>
        <h1 className="flex-1 truncate text-xl font-bold">{lead.name}</h1>
        <TempChip temperature={lead.temperature} score={lead.score} />
        <button type="button" onClick={() => { setSaved(null); setEditing(true) }}
          className="min-h-[44px] rounded-full border border-gray-300 px-3 text-sm font-semibold text-gray-800">Edit</button>
      </div>
      <p className="text-gray-600">{displayPhone(lead.phone)}</p>
      {!!lead.other_phones?.length && (
        <p className="text-sm text-gray-600" data-testid="other-phones">
          Also: {lead.other_phones.map((p, i) => <React.Fragment key={p}>{i > 0 && ', '}<a className="underline" href={`tel:${p}`}>{displayPhone(p)}</a></React.Fragment>)}
        </p>
      )}
      {saved && <p role="status" className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900">{saved}</p>}
      {editing && <EditBuyerSheet lead={lead} onDismiss={() => setEditing(false)} onSaved={(msg) => { setEditing(false); setSaved(msg); reload() }} />}
      {lead.callback_time && <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-900">Requested call time: {lead.callback_time}</p>}
      {contact && <p className={`rounded-xl px-3 py-2 text-sm font-semibold ${CONTACT_TONE[contact.tone]}`}>{contact.text}</p>}
      {cameFromLine(lead) && <p className="break-words text-sm text-gray-600"><PageLinks text={cameFromLine(lead)} /></p>}
      {pagesReadLine(lead) && <p data-testid="pages-read" className="break-words text-sm text-gray-600">{pagesReadLine(lead)}</p>}

      <div data-testid="contact-bar" className="sticky top-0 z-10 -mx-4 grid grid-cols-2 gap-3 border-b border-gray-200 bg-gray-50/95 px-4 py-2 backdrop-blur">
        <LinkBtn href={`tel:${lead.phone}`}>📞 {t('call')}</LinkBtn>
        <LinkBtn variant="whatsapp" href={whatsappChatUrl(waDigits(lead.phone), `Hi ${firstName}, this is regarding your property enquiry.`)} target="_blank" rel="noopener noreferrer">
          {t('whatsappMyPhone')}
        </LinkBtn>
      </div>
      <section aria-label="Log the call" className="space-y-1">
        <p className="text-sm font-semibold text-gray-800">Called them? Log it</p>
        <div className="grid grid-cols-2 gap-3">
          <Btn variant="secondary" disabled={busy} onClick={() => { setErr(null); setPending({ call: 'answered' }) }}>Answered</Btn>
          <Btn variant="secondary" disabled={busy} onClick={() => { setErr(null); setPending({ call: 'no_answer' }) }}>No answer</Btn>
        </div>
        {pending && 'call' in pending ? (
          <NoteConfirm
            title={pending.call === 'answered' ? 'They picked up: what did they say?' : 'No answer: what happened?'}
            placeholder={pending.call === 'answered' ? 'e.g. "Wants a 2 BHK, visit on Sunday"' : 'e.g. "Rang twice, switched off"'}
            busy={busy}
            error={err}
            onSave={savePending}
            onCancel={() => { setPending(null); setErr(null) }}
          />
        ) : (
          <p className="text-xs text-gray-500">No answer sets a follow-up for tomorrow. Each call is saved with a note.</p>
        )}
      </section>

      {lead.message && <TheirMessage raw={lead.message} />}

      {lead.outcome && (lead.stage === 'won' || lead.stage === 'lost') && (
        <OutcomeSummary
          outcome={lead.outcome}
          listingTitle={lead.outcome.listing_id ? titles[lead.outcome.listing_id] : null}
          busy={busy}
          onReopen={() => update('contacted')}
        />
      )}

      <section>
        <h2 className="mb-2 font-semibold">{t('stage')}</h2>
        <div className="flex flex-wrap gap-2">
          {STAGES.map((s) => (
            <button
              key={s.key}
              type="button"
              aria-pressed={lead.stage === s.key}
              disabled={busy}
              onClick={() => chooseStage(s.key)}
              className={`min-h-[44px] rounded-full border px-4 text-sm font-semibold ${lead.stage === s.key ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-700'}`}
            >
              {s.label}
            </button>
          ))}
        </div>
        {pending && 'stage' in pending && (
          <div className="mt-2">
            <NoteConfirm
              title={`Move to ${STAGES.find((x) => x.key === pending.stage)?.label ?? pending.stage}: why?`}
              placeholder='e.g. "Spoke to them, visit booked for Sunday"'
              busy={busy}
              error={err}
              onSave={savePending}
              onCancel={() => { setPending(null); setErr(null) }}
            />
          </div>
        )}
      </section>

      <FollowUpDue followUp={lead.follow_up} busy={busy} onSet={(iso) => patch({ follow_up_at: iso })} />
      {showDraft ? (
        <DraftPanel leadId={lead.id} phone={lead.phone} />
      ) : (
        <Btn variant="secondary" onClick={() => setShowDraft(true)}>{t('draftFollowUp')}</Btn>
      )}
      {normalizePhone(lead.phone) && (
        <div className="space-y-1">
          <Btn variant="whatsapp" disabled={busy} onClick={messageFromBrand}>{busy ? t('sending') : t('whatsappFromBrand')}</Btn>
          <p className="text-xs text-gray-500">{t('whatsappFromBrandHint')}</p>
        </div>
      )}

      <AiSummaryCard
        lead={lead}
        busy={busy}
        contactShown
        onSchedule={() => update('site_visit')}
        onFollowUp={() => setShowDraft(true)}
      />
      <BuyerBrief leadId={lead.id} phone={lead.phone} />

      <LeadConversations threads={threads} whatsapp={!!normalizePhone(lead.phone)} />

      {lead.handover && (
        <section aria-label="Passed to you" className="space-y-1 rounded-2xl border border-sky-200 bg-sky-50 p-3">
          <h2 className="font-semibold text-sky-900">Passed to you{lead.handover.at ? ` ${timeAgo(lead.handover.at)}` : ''}</h2>
          <p className="whitespace-pre-line break-words text-sm text-gray-900">{lead.handover.text}</p>
        </section>
      )}
      {owner && !lead.handover && <PassBox leadId={lead.id} />}

      <RequirementChips requirement={lead.requirement} />
      <MatchesList matches={lead.matches} />
      {lead.visits && lead.visits.length > 0 && <VisitTrails visits={lead.visits} />}

      <section className="space-y-2">
        <h2 className="font-semibold">{t('addNote')}</h2>
        <textarea aria-label={t('addNote')} className={`${inputCls} min-h-[80px] py-3`} placeholder={t('notePlaceholder')} value={note} onChange={(e) => setNote(e.target.value)} />
        <Btn variant="secondary" disabled={busy || !note.trim()} onClick={addNote}>{t('save')}</Btn>
      </section>
      {err && !sheet && !suggest && !pending && <div className="sticky z-10" style={ABOVE_TAB_BAR}><ErrorBox message={err} /></div>}

      {lead.notes.length > 0 && (
        <section>
          <h2 className="mb-2 font-semibold">{t('notes')}</h2>
          <ul className="space-y-2">
            {[...lead.notes].reverse().map((n, i) => (
              <li key={i} className="rounded-xl bg-white p-3 text-sm">
                <p>{n.text}</p>
                <p className="text-xs text-gray-500">{[timeAgo(n.ts), n.by_name ? `by ${n.by_name}` : ''].filter(Boolean).join(' · ')}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h2 className="mb-2 font-semibold">{t('timeline')}</h2>
        <ol className="space-y-2 border-l-2 border-blue-200 pl-4">
          {[...lead.timeline].reverse().map((ev, i) => (
            <li key={i} className="text-sm text-gray-800">{eventLabel(ev, ev.listing_id ? titles[ev.listing_id] : null)}</li>
          ))}
        </ol>
      </section>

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


/** A lead passed to this agent that they have not claimed: everything about the buyer except the number, and Claim, which shows
 *  it (owner, 6 Dec 2026: "we should not share the phone number unless the agent claims it"; backend inbox/desk.py claim). */
function ClaimFirst({ lead, threads, onClaimed }: { lead: LeadDetail; threads: InboxThreadFull[]; onClaimed: () => void }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const claim = async () => {
    setBusy(true)
    setErr(null)
    try {
      await deskApi.claim(lead.id)
      onClaimed()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-4 pb-4" data-testid="claim-first">
      <div className="flex items-center gap-2">
        <Link href="/studio/leads" className="flex min-h-[44px] min-w-[44px] items-center text-xl" aria-label={t('back')}>←</Link>
        <h1 className="flex-1 truncate text-xl font-bold">{lead.name}</h1>
        <TempChip temperature={lead.temperature} score={lead.score} />
      </div>
      <ProjectLine project={lead.project} bhk={lead.requirement?.bhk ?? null} />
      <div className="space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-4">
        <p className="font-semibold text-amber-900">Claim this lead to see the buyer&apos;s number and call them.</p>
        <p className="text-sm text-amber-900">Claiming tells the team you are on it. The clock keeps running until your first call.</p>
        <Btn disabled={busy} onClick={claim}>{busy ? t('loading') : 'Claim and show the number'}</Btn>
        {err && <ErrorBox message={err} />}
      </div>
      {lead.handover && (
        <section aria-label="Passed to you" className="space-y-1 rounded-2xl border border-sky-200 bg-sky-50 p-3">
          <h2 className="font-semibold text-sky-900">Passed to you{lead.handover.at ? ` ${timeAgo(lead.handover.at)}` : ''}</h2>
          <p className="whitespace-pre-line break-words text-sm text-gray-900">{lead.handover.text}</p>
        </section>
      )}
      <LeadConversations threads={threads} />
    </div>
  )
}

/** The lead's message as they wrote it, without our tracking tag; a sticker or voice note said in words, not quoted. */
function TheirMessage({ raw }: { raw: string }) {
  const t = buyerText(raw)
  if (!t.text) return null
  return <p className="rounded-xl bg-white p-3 text-gray-800">{t.note ? t.text : `“${t.text}”`}</p>
}
