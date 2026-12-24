/** What a lead's card says and offers first (Leads list and Pipeline, UX review of 22 Dec 2026): the one thing that matters now, and
 *  the buttons for it. */
import { nextFollowUp, whenText } from './followUp'
import { contactLine, shortContact, utcMs } from './leads'
import { isClosed } from './stages'
import type { Lead } from './types'

export type StepKind = 'not_delivered' | 'wrote' | 'overdue' | 'new' | 'visited' | 'today' | 'idle' | 'waiting' | 'later'
export type StepTone = 'bad' | 'action' | 'wait' | 'ok'
export interface NextStep { kind: StepKind; text: string; tone: StepTone; /** The other fact, when there are two. */ also: string | null; alsoLate: boolean }

const URGENT: StepKind[] = ['not_delivered', 'wrote', 'overdue', 'new', 'visited', 'today', 'idle']
const RANK: StepKind[] = [...URGENT, 'waiting', 'later']
/** No follow-up, no visit and nothing happening for this many days: the lead is being forgotten. */
export const IDLE_DAYS = 3
/** After this many days nobody is asked how an old visit went. */
const ASK_VISIT_DAYS = 14

/** The site visit still ahead, or done with nobody having said how it went; null when there is neither. */
function visitStep(lead: Pick<Lead, 'stage' | 'visit_at' | 'visit'>, now: Date): Omit<NextStep, 'also' | 'alsoLate'> | null {
  const at = utcMs(lead.visit_at)
  if (isNaN(at)) return null
  // price talk means the visit went well enough: nothing to ask
  const answered = utcMs(lead.visit?.at) >= at || lead.stage === 'negotiating' || now.getTime() - at > ASK_VISIT_DAYS * 86_400_000
  if (at <= now.getTime()) return answered ? null : { kind: 'visited', tone: 'action', text: `Visit was ${whenText(lead.visit_at, now)}: how did it go?` }
  const today = new Date(at).toDateString() === now.toDateString()
  return { kind: today ? 'today' : 'later', tone: today ? 'action' : 'ok', text: `Visit ${whenText(lead.visit_at, now)}` }
}

/** The first that is true: our WhatsApp never arrived, they wrote, a follow-up is late, nobody reached them, a visit is over and nobody
 *  said how it went, a call or visit is today, nothing is planned and it went quiet, we wait on them, one is due later. Null for a
 *  closed lead and when nothing is known. */
export function nextStep(lead: Pick<Lead, 'stage' | 'contact' | 'follow_up' | 'reminder_at' | 'visit_at' | 'visit' | 'last_activity_at'>, now: Date = new Date()): NextStep | null {
  if (isClosed(lead.stage)) return null
  const c = contactLine(lead.contact, now)
  const f = nextFollowUp(lead, now)
  const today = !!f && new Date(utcMs(f.iso)).toDateString() === now.toDateString()
  const due = f && { kind: (f.overdue ? 'overdue' : today ? 'today' : 'later') as StepKind, tone: (f.overdue ? 'bad' : today ? 'action' : 'ok') as StepTone,
    text: `${f.overdue ? 'Overdue: ' : f.alert ? '⏰ Follow up ' : 'Due '}${whenText(f.iso, now)}` }
  const state = lead.contact?.state
  const who = c && { kind: (state === 'not_delivered' ? 'not_delivered' : state === 'waiting_you' ? 'wrote' : state === 'not_contacted' ? 'new' : 'waiting') as StepKind, tone: c.tone, text: shortContact(lead.contact, now) }
  const visit = visitStep(lead, now)
  const quiet = Math.floor((now.getTime() - utcMs(lead.last_activity_at)) / 86_400_000)
  const idle = !due && !visit && quiet >= IDLE_DAYS ? { kind: 'idle' as const, tone: 'action' as const, text: `No next step, quiet ${quiet} days` } : null
  const [first, second] = [who, due, visit, idle].filter((x) => !!x).sort((a, b) => RANK.indexOf(a.kind) - RANK.indexOf(b.kind))
  if (!first) return null
  return { ...first, also: second?.text ?? null, alsoLate: second?.kind === 'overdue' }
}

export type LeadDo = 'reply' | 'whatsapp' | 'call' | 'number' | 'assign' | 'visit' | 'next'
export interface CardAction { do: LeadDo; label: string }

/**
 * The buttons of a card, the most useful first. `filled` says the first is the thing to do now; while we wait on the buyer nothing is.
 * Someone who gives leads out sees Assign first, unless the buyer is waiting: then the buyer comes first. The desk also calls a new
 * buyer before giving them to an agent.
 */
export function cardActions(lead: Lead, { canAssign = false, desk = false, now = new Date() }: { canAssign?: boolean; desk?: boolean; now?: Date } = {}): { actions: CardAction[]; filled: boolean } {
  // one given to an agent is theirs to work (the desk opens it or uses ⋯), and one a sales person only looks at has no buttons
  if (isClosed(lead.stage) || lead.read_only || (desk && lead.holder)) return { actions: [], filled: false }
  const kind = nextStep(lead, now)?.kind
  const locked = !!lead.phone_locked
  const reach = !!lead.phone || !!lead.can_whatsapp
  const write: CardAction | null = kind === 'wrote' ? { do: 'reply', label: 'Reply' } : reach ? { do: 'whatsapp', label: locked ? 'Message' : 'WhatsApp' } : null
  const speak: CardAction | null = locked ? { do: 'number', label: 'Ask number' } : lead.phone ? { do: 'call', label: 'Call' } : null
  const actions = (kind === 'wrote' || locked ? [write, speak] : [speak, write]).filter((x): x is CardAction => !!x)
  if (kind === 'visited') actions.unshift({ do: 'visit', label: 'Log visit' })
  if (kind === 'idle') actions.unshift({ do: 'next', label: 'Next step' })
  const buyerFirst = kind === 'wrote' || kind === 'overdue' || kind === 'not_delivered' || kind === 'visited' || (desk && kind === 'new')
  if (canAssign) actions.splice(buyerFirst ? 1 : 0, 0, { do: 'assign', label: 'Assign' })
  return { actions, filled: actions[0]?.do === 'assign' || (!!kind && URGENT.includes(kind)) }
}

/** The lead, open on one thing. The screen it opens over remembers its own filters and place (components/app/leads/). */
export function leadHref(id: string, what?: LeadDo | null): string {
  return `/studio/leads/${id}${what ? `?do=${what}` : ''}`
}

/** "Needs us first", the order lists open in: waiting on us (longest first), late follow-ups (oldest first), due today, then the latest activity. */
export function byUrgency(now: Date) {
  const key = (l: Lead): [number, number] => {
    const k = nextStep(l, now)?.kind
    if (k === 'wrote' || k === 'new' || k === 'not_delivered') return [0, utcMs(l.contact?.at) || 0]
    if (k === 'overdue') return [1, utcMs(l.follow_up?.due_at) || 0]
    if (k === 'visited' || k === 'today') return [2, Math.min(...[nextFollowUp(l, now)?.iso, l.visit_at].map((x) => utcMs(x) || Infinity))]
    return [3, -(utcMs(l.last_activity_at) || 0)]
  }
  return (a: Lead, b: Lead) => { const [x, y] = [key(a), key(b)]; return x[0] - y[0] || x[1] - y[1] }
}
